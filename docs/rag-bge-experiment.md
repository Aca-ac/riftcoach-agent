# BGE-M3 离线对照

仅替换向量模型，保留 13 节、开发集 80 题、RRF 60 和证据门槛 15 / 18%。前三和首位指审核前，口语为开发题 colloquial 子集。多目标命中任一节即算。未跑 20 道保留题。

|方案|前三命中 / 62|首位命中 / 62|口语前三 / 13|最终命中 / 62|误返 / 18|Q018 前三|Q018 最终|
|---|---|---|---|---|---|---|---|
|BM25|59|51|11|40|0|赢局与输局比较、早期死亡、假设验证|空|
|哈希|48|42|4|0|0|当前可用数据、可执行性、赢局与输局比较|空|
|原混合|56|46|8|40|0|赢局与输局比较、早期死亡、可执行性|空|
|BGE|56|47|8|0|0|样本稳定性、假设验证、可执行性|空|
|BM25 + BGE|60|50|12|40|0|样本稳定性、假设验证、早期死亡|空|

Q018「对线期老是被送回泉水，该从哪里查问题？」在新混合方案中早期死亡排第三，仍被双门槛拦截。两种纯向量方案都没有 BM25 分数，审核一定不通过。混合只比关键词多命中一题，首位反少一题。暂不改变默认配置。下一步独立评估语义证据通过条件与误返风险。

## 本地复现

Python 3.14，独立目录安装 numpy==2.5.5 onnxruntime==1.32.0 tokenizers==0.23.3。取 ModelScope Xenova/bge-m3 的 onnx/model_int8.onnx 和 tokenizer.json 放在同一目录。两文件 SHA256 按顺序为

```
a206e10e995aa2a833924bcd725ba5dd6c3425cd34bac3cf2b5677cd2a1c51d6
6710678b12670bc442b99edc952c4d996ae309a7020c1fa0096dd245c2faf790
```

本机 PowerShell 在仓库根目录运行

```powershell
$dir="$env:TEMP/riftcoach_bge_eval"
$env:PYTHONPATH="$dir;$env:TEMP/riftcoach_eval_deps"
python "$env:USERPROFILE/.codex/quick-check.py" python -m scripts.benchmark_rag_bge "$dir/model"
```

只用 CPU 和首个标记的归一化向量。临时目录可能被系统清理。未验证原精度模型、线上问答、生成质量或实际用户输入。
