"""Single-user loopback workbench for post-game ADC review."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, Field
from requests import RequestException

from app.agent.adc_review import review, PROMPTS
from functools import lru_cache
import os
from app.lol.riot_client import RiotClient


class Example:
    def get_recent_match_ids(self, subject, count, queue):
        return ["DEMO_1", "DEMO_2", "DEMO_3"]

    def get_match_detail(self, match):
        return {"metadata": {"matchId": match}, "info": {"gameDuration": 1800, "participants": [
            dict(puuid="sample", participantId=4, teamPosition="BOTTOM", teamId=100,
                 deaths=1, win=match == "DEMO_2"),
            dict(puuid="other", participantId=9, teamPosition="BOTTOM", teamId=200),
        ]}}

    def get_match_timeline(self, match):
        if match == "DEMO_3":
            raise ValueError("No timeline")
        return {"metadata": {"matchId": match}, "info": {"frames": [
            dict(timestamp=900000, events=[], participantFrames={
                "4": {"totalGold": 6700}, "9": {"totalGold": 6000}}),
            dict(timestamp=1800000, events=[
                dict(type="CHAMPION_KILL", timestamp=1200000, victimId=4),
                dict(type="ELITE_MONSTER_KILL", timestamp=1230000, monsterType="DRAGON",
                     killerTeamId=200 if match == "DEMO_1" else 100),
            ]),
        ]}}


class Question(BaseModel):
    coach: bool = False
    text: str = Field(min_length=1, max_length=300)
    player: str = Field(default="", max_length=80)
    demo: bool = True


app = FastAPI()
ROOT = Path(__file__).resolve().parents[1] / "data/runs/adc"


@lru_cache(maxsize=1)
def local_model():
    from scripts.benchmark_slang_routes import Rewrite
    return Rewrite(Path(os.environ["RIFTCOACH_QWEN_DIR"]))


def choose_prompt(facts, evidence):
    import numpy as np
    model = local_model()
    message = ("<|im_start|>system\\n为下路复盘选择录像检查项。A 资源站位，B 兵线支援。只答A或B。"
               "<|im_end|>\\n<|im_start|>user\\n" + str(facts["rows"]) + evidence.context[:350]
               + "<|im_end|>\\n<|im_start|>assistant\\n")
    ids = model.tokenizer.encode(message.replace("\\n", "\n")).ids
    cache = {item.name: np.zeros((1, 2, 0, 64), dtype=np.float32)
             for item in model.model.get_inputs() if item.name.startswith("past_key_values")}
    scores = model.model.run(["logits"], dict(cache, input_ids=np.array([ids], dtype=np.int64),
                             attention_mask=np.ones((1, len(ids)), dtype=np.int64),
                             position_ids=np.arange(len(ids), dtype=np.int64)[None, :]))[0]
    return PROMPTS[int(np.argmax([scores[0, -1, model.tokenizer.token_to_id(token)]
                                  for token in ("A", "B")]))]


@app.post("/review", response_class=PlainTextResponse)
def submit(body: Question):
    if body.coach and not os.getenv("RIFTCOACH_QWEN_DIR"):
        return "如需模型建议，请先配置 RIFTCOACH_QWEN_DIR 或关闭模型。"
    coach = choose_prompt if body.coach else None
    if body.demo:
        return review(Example(), "sample", body.text, ROOT, True, coach)
    parts = body.player.strip().split("#")
    if len(parts) != 2 or not all(parts):
        return "请填写玩家名#标签。"
    try:
        client = RiotClient()
        subject = client.get_account_by_riot_id(*parts)["puuid"]
        return review(client, subject, body.text, ROOT, coach=coach)
    except RuntimeError:
        return "请先在本机配置 RIOT_API_KEY 和 RIOT_REGION。"
    except (RequestException, KeyError, ValueError, TypeError):
        return "无法核实战绩，请检查区域、玩家名和 Riot 服务。"


@app.get("/", response_class=HTMLResponse)
def home():
    return """<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>下路复盘 · RiftCoach</title>
<style>body{margin:7vh auto;padding:0 5%;max-width:760px;background:#091925;color:#e8f1f2;font:17px/1.7 system-ui}
small{color:#83dfcc;letter-spacing:2px}input,textarea,button{font:inherit;border-radius:8px;padding:10px}
textarea,input[type=text]{box-sizing:border-box;width:100%;color:inherit;background:#142935;border:1px solid #416372;margin:12px 0}
button{background:#9ce7ce;color:#082b30;border:0;cursor:pointer}article{white-space:pre-wrap;margin:25px 0;border-top:1px solid #315061;padding-top:18px}</style>
<small>RIFTCOACH / 赛后分析</small><h1>下路领先之后，发生了什么？</h1>
<form><label><input id="demo" type="checkbox" checked> 使用模拟对局</label>
<input id="player" type="text" placeholder="真实战绩请取消模拟并输入玩家名#标签" disabled>
<textarea id="question" maxlength="300" required>为什么我最近玩 ADC 明明对线有优势，最后却总是输？</textarea>
<button>开始复盘</button></form><article aria-live="polite">审核通过后，训练目标将保存在本机。</article>
<script>
const form=document.querySelector('form'),out=document.querySelector('article'),button=document.querySelector('button');
const demo=document.querySelector('#demo'),player=document.querySelector('#player');
demo.onchange=()=>{player.disabled=demo.checked};
form.onsubmit=async event=>{
event.preventDefault();button.disabled=true;out.textContent='正在核对战绩与时间线…';
try{const response=await fetch('/review',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({demo:demo.checked,player:player.value,text:document.querySelector('#question').value})});
out.textContent=response.ok?await response.text():'复盘未完成，请检查输入和本地服务。'}
catch{out.textContent='本地服务暂时不可用。'}finally{button.disabled=false}};
</script></html>"""


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8765)
