# 下路复盘开发页

在项目根目录启动 python -m scripts.adc_workbench，另开终端进入 web 运行 npm run dev，打开 http://127.0.0.1:4173/adc 。单人本机使用，开发代理连接本机 8765，未启用生产认证。默认模拟，不要将服务暴露给其他用户。

真实模式需要本地 .env 配置 RIOT_API_KEY 和 RIOT_REGION。可选模型使用 RIFTCOACH_QWEN_DIR 指向 docs/rag-slang-routes.md 中的模型目录，依赖 numpy、tokenizers 和 onnxruntime。模型从两个固定录像问题中选择，不能改写数字。原始比赛仅在本次独立复核时使用。训练历史存放在 data/runs/adc，按首次见到的对局计数，无法证明玩家实际练习。

在两项服务运行、已安装 Playwright 浏览器并配置模型后，运行 node web/adc-check.cjs。可选 ADC_BROWSER 指定本机 Chromium 可执行文件。
