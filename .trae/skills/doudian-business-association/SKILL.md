---
name: "doudian-business-association"
description: "Automates the Doudian business opportunity association workflow using Playwright. Invoke when user asks to automate product association for business opportunities, or when processing multiple opportunity keywords with repetitive association steps."
---

# Doudian Business Opportunity Association Automation

This skill provides Playwright-based automation for the Doudian (抖店) business opportunity association process.

## When to Use

Invoke this skill when:
- User wants to automate associating products with business opportunity keywords
- User needs to repeatedly click through opportunity keywords and associate products
- User wants to batch process multiple business opportunity associations
- User provides a Playwright script template for the association flow

## Process Flow

Based on the provided script, the automation follows this flow:

1. **Navigate to Business Opportunity Center**
   - URL: `https://fxg.jinritemai.com/ffa/bu/NewBusinessCenter/Records?activeTab=auto_sign_up`

2. **For Each Business Opportunity Keyword:**
   - Click on the opportunity keyword (e.g., "男士短袖T恤")
   - Click "关联商品" (Associate Product) button
   - Enter filter keyword in product search box
   - Select "10 条/页" (10 items per page)
   - Select all visible products (current 10 items)
   - Click "提交" (Submit) button
   - Handle confirmation dialog if needed
   - Repeat for next opportunity keyword

3. **Pagination Handling:**
   - When products are exhausted (no more selectable items)
   - Move to next opportunity keyword
   - Continue until all opportunity keywords are processed

## Implementation Requirements

### Core Components

```typescript
// Main automation function signature
async function automateBusinessAssociation(
  page: Page,
  opportunityKeywords: string[],
  filterKeyword: string
): Promise<AssociationResult>
```

### Key Functions

1. **navigateToBusinessCenter()** - Navigate to the business opportunity center
2. **selectOpportunityKeyword(keyword: string)** - Click on specific opportunity keyword
3. **associateProducts(filterKeyword: string)** - Main association logic
4. **selectAllVisibleProducts()** - Select all products on current page
5. **submitAndConfirm()** - Submit selection and handle confirmation
6. **isProductsExhausted()** - Check if no more products available
7. **processAllKeywords()** - Loop through all opportunity keywords

### Error Handling

- Handle navigation timeouts
- Retry failed association attempts (max 3 retries)
- Log each step for debugging
- Graceful handling of missing UI elements
- Handle "no products available" scenario

### Configuration

- Default items per page: 10
- Retry attempts: 3
- Timeout for UI operations: 5000ms
- Page load timeout: 30000ms

## Code Structure

```typescript
// File: doudian-business-association.ts

interface AssociationResult {
  success: boolean;
  processedKeywords: number;
  totalAssociated: number;
  failedKeywords: string[];
  errors: string[];
}

interface OpportunityConfig {
  keyword: string;
  filterKeyword: string;
  maxRetries?: number;
}
```

## Usage Example

```typescript
import { test, expect } from '@playwright/test';

test('automate business association', async ({ page }) => {
  const keywords = ['男士短袖T恤', '女士连衣裙', '运动鞋'];
  const result = await automateBusinessAssociation(page, keywords, '男士');

  console.log(`Processed: ${result.processedKeywords} keywords`);
  console.log(`Total associated: ${result.totalAssociated} products`);
});
```

## Implementation Notes

- Uses Playwright for browser automation
- Implements selector strategies from provided script
- Handles dynamic content loading
- Supports customizable pagination (default 10 items/page)
- Includes proper waiting strategies for UI updates
