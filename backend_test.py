"""
Backend API tests for catalog card layout fixes.

Tests:
1. GET /api/products?limit=10 - verify every product's short_desc:
   - Does NOT end with '…' or '...'
   - Length is 60-220 chars
   - Contains at least one period
"""
import requests
import sys
import re
from typing import Dict, Any

BASE_URL = "https://aggroo-staging.preview.emergentagent.com/api"

class ProductDescriptionTester:
    def __init__(self):
        self.tests_run = 0
        self.tests_passed = 0
        self.issues = []

    def log_pass(self, test_name: str):
        self.tests_run += 1
        self.tests_passed += 1
        print(f"✅ PASS: {test_name}")

    def log_fail(self, test_name: str, reason: str):
        self.tests_run += 1
        issue = f"{test_name}: {reason}"
        self.issues.append(issue)
        print(f"❌ FAIL: {issue}")

    def test_short_desc_format(self):
        """Test that all products have properly formatted short_desc."""
        print("\n🔍 Testing short_desc format for products...")
        try:
            response = requests.get(f"{BASE_URL}/products?limit=10", timeout=10)
            if response.status_code != 200:
                self.log_fail("Products list API", f"Status {response.status_code}")
                return
            
            data = response.json()
            products = data.get("items", [])
            
            if not products:
                self.log_fail("Products list", "No products returned")
                return
            
            print(f"   ℹ️  Testing {len(products)} products...")
            
            for product in products:
                name = product.get("name", "Unknown")
                short_desc = product.get("short_desc", "")
                
                # Test 1: Not empty
                if not short_desc:
                    self.log_fail(f"{name}: short_desc", "Empty short_desc")
                    continue
                
                # Test 2: Does NOT end with '…' or '...'
                if short_desc.endswith('…') or short_desc.endswith('...'):
                    self.log_fail(f"{name}: short_desc", f"Ends with ellipsis: '{short_desc[-20:]}'")
                    continue
                
                # Test 3: Length is 60-220 chars
                length = len(short_desc)
                if length < 60 or length > 220:
                    self.log_fail(f"{name}: short_desc length", f"Length {length} chars (expected 60-220)")
                    continue
                
                # Test 4: Contains at least one period
                if '.' not in short_desc:
                    self.log_fail(f"{name}: short_desc", "No period found (should have complete sentences)")
                    continue
                
                self.log_pass(f"{name}: short_desc format ({length} chars)")
                print(f"      Preview: {short_desc[:80]}...")
                
        except Exception as e:
            self.log_fail("Products list API", str(e))

    def test_specific_product(self, slug: str, product_name: str):
        """Test specific product mentioned in the review request."""
        print(f"\n🔍 Testing specific product: {product_name} ({slug})...")
        try:
            response = requests.get(f"{BASE_URL}/products/{slug}", timeout=10)
            if response.status_code != 200:
                self.log_fail(f"Product {slug} API", f"Status {response.status_code}")
                return None
            
            product = response.json()
            
            # Test short_desc format
            short_desc = product.get("short_desc", "")
            name = product.get("name", "")
            
            if not short_desc:
                self.log_fail(f"{product_name}: short_desc", "Empty")
                return product
            
            # Check for ellipsis
            if short_desc.endswith('…') or short_desc.endswith('...'):
                self.log_fail(f"{product_name}: short_desc", f"Ends with ellipsis")
            else:
                self.log_pass(f"{product_name}: No trailing ellipsis")
            
            # Check length
            length = len(short_desc)
            if 60 <= length <= 220:
                self.log_pass(f"{product_name}: Length OK ({length} chars)")
            else:
                self.log_fail(f"{product_name}: Length", f"{length} chars (expected 60-220)")
            
            # Check for period
            if '.' in short_desc:
                self.log_pass(f"{product_name}: Contains period")
            else:
                self.log_fail(f"{product_name}: No period", "Should have complete sentences")
            
            print(f"   ℹ️  Name: {name}")
            print(f"   ℹ️  Short desc: {short_desc}")
            
            return product
            
        except Exception as e:
            self.log_fail(f"Product {slug} API", str(e))
            return None

    def run_all_tests(self):
        """Run all backend tests."""
        print("=" * 70)
        print("BACKEND API TESTS - Catalog Card Layout Fixes")
        print("=" * 70)
        
        # Test 1: Short desc format for first 10 products
        self.test_short_desc_format()
        
        # Test 2: Specific product mentioned in review request
        self.test_specific_product(
            "antistresant-zi-stimuliuiuchim-efektom-flores-flores",
            "FLORES"
        )
        
        # Summary
        print("\n" + "=" * 70)
        print(f"SUMMARY: {self.tests_passed}/{self.tests_run} tests passed")
        print("=" * 70)
        
        if self.issues:
            print("\n❌ ISSUES FOUND:")
            for issue in self.issues:
                print(f"  • {issue}")
            return 1
        else:
            print("\n✅ All tests passed!")
            return 0

def main():
    tester = ProductDescriptionTester()
    return tester.run_all_tests()

if __name__ == "__main__":
    sys.exit(main())
