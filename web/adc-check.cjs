const { chromium } = require("playwright")
;(async () => {
  const browser = await chromium.launch({executablePath:process.env.ADC_BROWSER})
  try {
    const page = await browser.newPage()
    page.setDefaultTimeout(8000)
    page.on('pageerror', error => console.error(error.message))
    await page.goto("http://127.0.0.1:4173/adc")
    await page.getByText("本地模型选择录像检查项").click()
    for (let round=0;round<2;round++) {
      const response = page.waitForResponse(res=>res.url().endsWith("/review"))
      await page.getByRole("button",{name:"开始复盘"}).click()
      const result = await (await response).text()
      console.log(round, result.slice(0,100),result.slice(-120))
      if(!result.includes("模型建议") || !result.includes("经济差 +700") ||
         (round && !result.includes("没有新对局"))) throw Error("unexpected report")
      await page.locator("article").getByText(/模型建议/).or(page.locator("article").filter({hasText:"模型建议"})).first().waitFor()
    }
  } finally { await browser.close() }
})().catch(error=>{console.error(error);process.exitCode=1})
