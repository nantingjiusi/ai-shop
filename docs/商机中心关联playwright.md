import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto('https://fxg.jinritemai.com/ffa/bu/NewBusinessCenter/Records?activeTab=auto_sign_up&btm_ppre=a0.b0.c0.d0&btm_pre=..c0.d0&source=business_center');
  await page.getByText('男士短袖T恤').click();
  await page.getByRole('button', { name: '关联商品' }).click();
  await page.getByRole('textbox', { name: '商品信息' }).click();
  await page.getByRole('textbox', { name: '商品信息' }).fill('男士');
  await page.locator('#rc_select_0').click();
  await page.getByRole('row', { name: '商品信息 当前到手价 类目 品牌' }).getByLabel('', { exact: true }).check();
  await page.getByRole('button', { name: '提交' }).click();
  await page.getByRole('dialog').getByRole('button', { name: '取消' }).click();
  await page.locator('#clue-list-container').getByText('男士短袖T恤').click();
  await page.getByRole('button', { name: '关联商品' }).click();
  await page.getByRole('textbox', { name: '商品信息' }).click();
  await page.getByRole('textbox', { name: '商品信息' }).fill('男士');
  await page.locator('span').filter({ hasText: '条/页' }).click();
  await page.getByText('10 条/页').click();
  await page.getByRole('columnheader', { name: '商品信息' }).click();
  await page.getByRole('row', { name: '商品信息 当前到手价 类目 品牌' }).getByLabel('', { exact: true }).check();
  await page.getByRole('button', { name: '提交' }).click();
  await page.getByRole('dialog').getByRole('button', { name: '取消' }).click();
});