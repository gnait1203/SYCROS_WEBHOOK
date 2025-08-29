#!/bin/bash
# Test script for SYCROS Grafana Webhook Adapter

set -e

BASE_URL="${BASE_URL:-http://127.0.0.1:8080}"
TEST_DATA_DIR="${TEST_DATA_DIR:-test_data}"

echo "=== SYCROS Webhook Adapter Test Suite ==="
echo "Base URL: $BASE_URL"
echo

# Test health endpoint
echo "1. Testing health endpoint..."
curl -s "$BASE_URL/healthz" | jq . || echo "Health check failed"
echo

# Test readiness endpoint
echo "2. Testing readiness endpoint..."
curl -s "$BASE_URL/ready" | jq . || echo "Readiness check failed"
echo

# Test metrics endpoint
echo "3. Testing metrics endpoint..."
curl -s "$BASE_URL/metrics" | jq . || echo "Metrics check failed"
echo

# Test basic webhook without auth
echo "4. Testing basic webhook (firing alert)..."
curl -X POST "$BASE_URL/webhook/grafana" \
  -H 'Content-Type: application/json' \
  -d @"$TEST_DATA_DIR/sample-firing.json" \
  -w "\nHTTP Status: %{http_code}\n" | jq . || echo "Basic webhook test failed"
echo

echo "5. Testing basic webhook (resolved alert)..."
curl -X POST "$BASE_URL/webhook/grafana" \
  -H 'Content-Type: application/json' \
  -d @"$TEST_DATA_DIR/sample-resolved.json" \
  -w "\nHTTP Status: %{http_code}\n" | jq . || echo "Resolved webhook test failed"
echo

echo "6. Testing custom payload..."
curl -X POST "$BASE_URL/webhook/grafana" \
  -H 'Content-Type: application/json' \
  -d @"$TEST_DATA_DIR/sample-custom.json" \
  -w "\nHTTP Status: %{http_code}\n" | jq . || echo "Custom payload test failed"
echo

echo "7. Testing duplicate detection (sending same alert twice)..."
echo "First request:"
curl -X POST "$BASE_URL/webhook/grafana" \
  -H 'Content-Type: application/json' \
  -d @"$TEST_DATA_DIR/sample-firing.json" \
  -w "\nHTTP Status: %{http_code}\n" | jq . || echo "First duplicate test failed"
echo
echo "Second request (should be deduplicated):"
curl -X POST "$BASE_URL/webhook/grafana" \
  -H 'Content-Type: application/json' \
  -d @"$TEST_DATA_DIR/sample-firing.json" \
  -w "\nHTTP Status: %{http_code}\n" | jq . || echo "Second duplicate test failed"
echo

echo "8. Testing invalid JSON..."
curl -X POST "$BASE_URL/webhook/grafana" \
  -H 'Content-Type: application/json' \
  -d '{"invalid": json}' \
  -w "\nHTTP Status: %{http_code}\n" | jq . || echo "Invalid JSON test returned unexpected result"
echo

echo "=== Test Suite Complete ===" 