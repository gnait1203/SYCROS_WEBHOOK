#!/bin/bash
# HMAC authentication test script

set -e

BASE_URL="${BASE_URL:-http://127.0.0.1:8080}"
TEST_DATA_DIR="${TEST_DATA_DIR:-test_data}"
HMAC_SECRET="${HMAC_SECRET:-your-secret-key}"

echo "=== HMAC Authentication Test ==="
echo "Base URL: $BASE_URL"
echo "HMAC Secret: ${HMAC_SECRET:0:4}***"
echo

# Function to generate HMAC signature
generate_hmac_signature() {
    local body="$1"
    local timestamp="$2"
    local payload
    
    if [ -n "$timestamp" ]; then
        payload="$timestamp:$body"
    else
        payload="$body"
    fi
    
    echo -n "$payload" | openssl dgst -sha256 -hmac "$HMAC_SECRET" -hex | awk '{print "sha256=" $2}'
}

# Read test data
body="$(cat "$TEST_DATA_DIR/sample-firing.json")"
timestamp="$(date +%s)"

# Generate signature
signature="$(generate_hmac_signature "$body" "$timestamp")"

echo "Testing HMAC authentication..."
echo "Timestamp: $timestamp"
echo "Signature: $signature"
echo

# Test with valid HMAC
echo "1. Testing with valid HMAC signature..."
curl -X POST "$BASE_URL/webhook/grafana" \
  -H 'Content-Type: application/json' \
  -H "X-Grafana-Alerting-Signature: $signature" \
  -H "X-Grafana-Alerting-Timestamp: $timestamp" \
  -d "$body" \
  -w "\nHTTP Status: %{http_code}\n" | jq . || echo "Valid HMAC test failed"
echo

# Test with invalid signature
echo "2. Testing with invalid HMAC signature..."
curl -X POST "$BASE_URL/webhook/grafana" \
  -H 'Content-Type: application/json' \
  -H "X-Grafana-Alerting-Signature: sha256=invalid" \
  -H "X-Grafana-Alerting-Timestamp: $timestamp" \
  -d "$body" \
  -w "\nHTTP Status: %{http_code}\n" | jq . || echo "Invalid HMAC returned unexpected result"
echo

# Test without signature
echo "3. Testing without HMAC signature..."
curl -X POST "$BASE_URL/webhook/grafana" \
  -H 'Content-Type: application/json' \
  -d "$body" \
  -w "\nHTTP Status: %{http_code}\n" | jq . || echo "No HMAC returned unexpected result"
echo

# Test with expired timestamp (if timestamp validation is enabled)
old_timestamp="$((timestamp - 400))"  # 400 seconds ago (older than 300s default)
old_signature="$(generate_hmac_signature "$body" "$old_timestamp")"

echo "4. Testing with expired timestamp..."
curl -X POST "$BASE_URL/webhook/grafana" \
  -H 'Content-Type: application/json' \
  -H "X-Grafana-Alerting-Signature: $old_signature" \
  -H "X-Grafana-Alerting-Timestamp: $old_timestamp" \
  -d "$body" \
  -w "\nHTTP Status: %{http_code}\n" | jq . || echo "Expired timestamp returned unexpected result"
echo

echo "=== HMAC Test Complete ===" 