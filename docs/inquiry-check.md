# 工作台追问验收 2026-12-15

原入口在真实 checkpointed 事件处拒绝加载。web/src/api/decoders.ts 兼容该码，保留未知事件拒绝机制。旧入口将掉点、去掉辅助、上次那个毛病改了吗均显示为全位置发起复盘。

web/src/workbench/inquiry.ts 将常见说法解析成场次、分路、结果、时间和指标。GeneralReview 在玩家组件内仅保留最新条件，页面重载或切换玩家后重置。核对已有记录不发模型请求。仅按已有投影顺序选取比赛，截断和缺失事件不能用零代替。中期默认从第 15 分钟到第 25 分钟前，以实际比赛结束为限。黑话仅作调查线索。

打开工作台选择 Hide on bush#KR1。真实历史记录 review_d508d6a84eed4417b597a95d3000bc21。询问最近十局中期总是黑屏，随后把辅助那几场拿掉呢，最后只算上单。结果分别为 10 局 12 次、9 局 12 次和 3 局 5 次。上路可以复核 KR_8421541861。独立 evidence 接口 409，界面提示部分证据缺失。统计来自时间线。

训练通过候选确认接口保存计划，停止仅改变状态。TrainingInquiry.test.tsx 为模拟接口，重新挂载时注入个人计划。真实观察账号不写个人训练。测试命令在 web 下运行 npm run test:unit -- src/workbench src/components/TrainingInquiry.test.tsx src/api/decoders.test.ts。不可由这批样例推断开放语义准确率、实际长期收益或完整模型节省比例。
