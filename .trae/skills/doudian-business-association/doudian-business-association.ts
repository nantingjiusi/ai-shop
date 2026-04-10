import { test, expect, Page, Locator } from '@playwright/test';

export interface AssociationResult {
  success: boolean;
  processedKeywords: number;
  totalAssociated: number;
  failedKeywords: string[];
  errors: string[];
}

export interface OpportunityConfig {
  keyword: string;
  filterKeyword: string;
  maxRetries?: number;
}

const BUSINESS_CENTER_URL = 'https://fxg.jinritemai.com/ffa/bu/NewBusinessCenter/Records?activeTab=auto_sign_up';
const ITEMS_PER_PAGE = 10;
const DEFAULT_TIMEOUT = 5000;
const PAGE_LOAD_TIMEOUT = 30000;

export async function navigateToBusinessCenter(page: Page): Promise<void> {
  await page.goto(BUSINESS_CENTER_URL, { timeout: PAGE_LOAD_TIMEOUT });
  await page.waitForLoadState('networkidle');
}

export async function selectOpportunityKeyword(
  page: Page,
  keyword: string
): Promise<boolean> {
  try {
    const keywordLocator = page.locator('#clue-list-container').getByText(keyword);
    await keywordLocator.click();
    await page.waitForTimeout(1000);
    return true;
  } catch (error) {
    console.error(`Failed to click keyword: ${keyword}`, error);
    return false;
  }
}

export async function clickAssociateProductButton(page: Page): Promise<boolean> {
  try {
    const associateButton = page.getByRole('button', { name: '关联商品' });
    await associateButton.click();
    await page.waitForTimeout(500);
    return true;
  } catch (error) {
    console.error('Failed to click associate product button', error);
    return false;
  }
}

export async function enterFilterKeyword(
  page: Page,
  filterKeyword: string
): Promise<boolean> {
  try {
    const searchBox = page.getByRole('textbox', { name: '商品信息' });
    await searchBox.click();
    await searchBox.fill(filterKeyword);
    await page.waitForTimeout(500);

    const selectDropdown = page.locator('#rc_select_0');
    await selectDropdown.click();
    await page.waitForTimeout(500);

    return true;
  } catch (error) {
    console.error('Failed to enter filter keyword', error);
    return false;
  }
}

export async function selectItemsPerPage(page: Page, count: number = ITEMS_PER_PAGE): Promise<boolean> {
  try {
    const itemsPerPageLocator = page.locator('span').filter({ hasText: '条/页' });
    await itemsPerPageLocator.click();
    await page.waitForTimeout(300);

    const option = page.getByText(`${count} 条/页`);
    await option.click();
    await page.waitForTimeout(500);

    return true;
  } catch (error) {
    console.error('Failed to select items per page', error);
    return false;
  }
}

export async function selectAllVisibleProducts(page: Page): Promise<boolean> {
  try {
    const tableHeader = page.getByRole('columnheader', { name: '商品信息' });
    await tableHeader.click();
    await page.waitForTimeout(300);

    const checkbox = page.getByRole('row', { name: '商品信息 当前到手价 类目 品牌' }).getByLabel('', { exact: true });
    await checkbox.check();
    await page.waitForTimeout(300);

    return true;
  } catch (error) {
    console.error('Failed to select all visible products', error);
    return false;
  }
}

export async function submitSelection(page: Page): Promise<boolean> {
  try {
    const submitButton = page.getByRole('button', { name: '提交' });
    await submitButton.click();
    await page.waitForTimeout(500);

    const cancelButton = page.getByRole('dialog').getByRole('button', { name: '取消' });
    const isDialogVisible = await cancelButton.isVisible().catch(() => false);

    if (isDialogVisible) {
      await cancelButton.click();
      await page.waitForTimeout(300);
    }

    return true;
  } catch (error) {
    console.error('Failed to submit selection', error);
    return false;
  }
}

export async function isProductsExhausted(page: Page): Promise<boolean> {
  try {
    const checkbox = page.getByRole('row', { name: '商品信息 当前到手价 类目 品牌' }).getByLabel('', { exact: true });
    const isChecked = await checkbox.isChecked().catch(() => false);
    return !isChecked;
  } catch (error) {
    return true;
  }
}

export async function associateProductsForKeyword(
  page: Page,
  config: OpportunityConfig
): Promise<{ success: boolean; count: number; error?: string }> {
  const { keyword, filterKeyword, maxRetries = 3 } = config;
  let attempt = 0;
  let totalAssociated = 0;

  while (attempt < maxRetries) {
    try {
      const clicked = await selectOpportunityKeyword(page, keyword);
      if (!clicked) {
        attempt++;
        continue;
      }

      const buttonClicked = await clickAssociateProductButton(page);
      if (!buttonClicked) {
        attempt++;
        continue;
      }

      const keywordEntered = await enterFilterKeyword(page, filterKeyword);
      if (!keywordEntered) {
        attempt++;
        continue;
      }

      const pageSelected = await selectItemsPerPage(page, ITEMS_PER_PAGE);
      if (!pageSelected) {
        attempt++;
        continue;
      }

      const allSelected = await selectAllVisibleProducts(page);
      if (!allSelected) {
        attempt++;
        continue;
      }

      const submitted = await submitSelection(page);
      if (submitted) {
        totalAssociated += ITEMS_PER_PAGE;
      }

      attempt++;
    } catch (error) {
      console.error(`Attempt ${attempt + 1} failed for keyword: ${keyword}`, error);
      attempt++;
    }
  }

  return {
    success: attempt < maxRetries,
    count: totalAssociated,
    error: attempt >= maxRetries ? 'Max retries exceeded' : undefined
  };
}

export async function automateBusinessAssociation(
  page: Page,
  opportunityKeywords: string[],
  filterKeyword: string
): Promise<AssociationResult> {
  const result: AssociationResult = {
    success: true,
    processedKeywords: 0,
    totalAssociated: 0,
    failedKeywords: [],
    errors: []
  };

  await navigateToBusinessCenter(page);

  for (const keyword of opportunityKeywords) {
    try {
      const config: OpportunityConfig = {
        keyword,
        filterKeyword,
        maxRetries: 3
      };

      const keywordResult = await associateProductsForKeyword(page, config);

      if (keywordResult.success) {
        result.processedKeywords++;
        result.totalAssociated += keywordResult.count;
      } else {
        result.failedKeywords.push(keyword);
        result.errors.push(keywordResult.error || 'Unknown error');
      }
    } catch (error) {
      result.failedKeywords.push(keyword);
      result.errors.push(error instanceof Error ? error.message : 'Unknown error');
      result.success = false;
    }
  }

  return result;
}

export async function processAllKeywords(
  page: Page,
  keywords: string[],
  filterKeyword: string,
  callback?: (progress: { current: number; total: number; keyword: string }) => void
): Promise<AssociationResult> {
  const result: AssociationResult = {
    success: true,
    processedKeywords: 0,
    totalAssociated: 0,
    failedKeywords: [],
    errors: []
  };

  await navigateToBusinessCenter(page);

  for (let i = 0; i < keywords.length; i++) {
    const keyword = keywords[i];

    if (callback) {
      callback({ current: i + 1, total: keywords.length, keyword });
    }

    try {
      const config: OpportunityConfig = {
        keyword,
        filterKeyword,
        maxRetries: 3
      };

      const keywordResult = await associateProductsForKeyword(page, config);

      if (keywordResult.success) {
        result.processedKeywords++;
        result.totalAssociated += keywordResult.count;
      } else {
        result.failedKeywords.push(keyword);
        result.errors.push(keywordResult.error || 'Unknown error');
      }
    } catch (error) {
      result.failedKeywords.push(keyword);
      result.errors.push(error instanceof Error ? error.message : 'Unknown error');
      result.success = false;
    }
  }

  return result;
}

test.describe('抖店商机关联自动化测试', () => {
  test('单条商机关联流程', async ({ page }) => {
    await navigateToBusinessCenter(page);

    const result = await associateProductsForKeyword(page, {
      keyword: '男士短袖T恤',
      filterKeyword: '男士',
      maxRetries: 3
    });

    console.log('Result:', result);
    expect(result.success).toBeTruthy();
  });

  test('多条商机关联流程', async ({ page }) => {
    const keywords = ['男士短袖T恤', '女士连衣裙', '运动鞋'];
    const result = await automateBusinessAssociation(page, keywords, '男士');

    console.log('Processed Keywords:', result.processedKeywords);
    console.log('Total Associated:', result.totalAssociated);
    console.log('Failed Keywords:', result.failedKeywords);
    expect(result.success).toBeTruthy();
  });

  test('带进度回调的多条商机关联', async ({ page }) => {
    const keywords = ['男士短袖T恤', '女士连衣裙', '运动鞋'];

    const result = await processAllKeywords(
      page,
      keywords,
      '男士',
      (progress) => {
        console.log(`Progress: ${progress.current}/${progress.total} - Processing: ${progress.keyword}`);
      }
    );

    console.log('Final Result:', result);
    expect(result.success).toBeTruthy();
  });
});

export default {
  navigateToBusinessCenter,
  selectOpportunityKeyword,
  clickAssociateProductButton,
  enterFilterKeyword,
  selectItemsPerPage,
  selectAllVisibleProducts,
  submitSelection,
  isProductsExhausted,
  associateProductsForKeyword,
  automateBusinessAssociation,
  processAllKeywords
};
