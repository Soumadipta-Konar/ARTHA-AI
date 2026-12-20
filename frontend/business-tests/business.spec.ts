
import {test,expect} from '@playwright/test';
test('company demo compares terms, shows evidence and fits mobile',async({page,request})=>{
 const r=await request.post('http://127.0.0.1:8017/api/auth/login',{data:{username:'business-demo',password:process.env.ARTHA_E2E_PASSWORD}});
 expect(r.status()).toBe(200);
 await page.goto('/business-preview/');
 await page.getByLabel('Username').fill('business-demo');
 await page.getByLabel('Password').fill(process.env.ARTHA_E2E_PASSWORD!);
 await page.getByRole('button',{name:'Sign in',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Commercial policy checks'})).toBeVisible();
 // Existing LoginPage redirects to / on success. Reopen the isolated harness with its persisted session.
 await page.goto('/business-preview/');
 await expect(page.getByRole('heading',{name:'ELIGIBLE',exact:true})).toBeVisible();
 await expect(page.getByText('12/12 settled invoices')).toBeVisible();
 await page.getByText('Invoice timeline').click();
 await expect(page.getByText('repeat-01',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'New',exact:true}).click();
 await expect(page.getByRole('heading',{name:'PREPAYMENT',exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Pay today',exact:true}).click();
 await expect(page.getByRole('heading',{name:'ELIGIBLE',exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Unknown',exact:true}).click();
 await expect(page.getByRole('heading',{name:'REVIEW',exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Repeat',exact:true}).click();
 await page.getByLabel('Price in INR').fill('18000');
 await page.getByLabel('Quantity').fill('20');
 await page.getByLabel('Price basis').selectOption('total');
 await expect(page.getByRole('heading',{name:'ELIGIBLE',exact:true})).toBeVisible();
 await expect(page.getByText(/900.00 per unit/)).toBeVisible();
 await page.screenshot({path:'test-results/business-desktop.png',fullPage:true});
 await page.setViewportSize({width:390,height:844});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
 await page.screenshot({path:'test-results/business-mobile.png',fullPage:true});
});
