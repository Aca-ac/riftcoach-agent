import { useState } from "react"

export function AdcReview() {
  const [demo, setDemo] = useState(true)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState("")
  return <main style={{maxWidth:760,margin:"auto",padding:"6vh 24px",lineHeight:1.75}}>
    <small>RIFTCOACH · 本地训练</small>
    <h1>下路领先之后</h1>
    <form style={{display:"grid",gap:16}} onSubmit={async event => {
      event.preventDefault()
      const data = new FormData(event.currentTarget)
      setBusy(true)
      setResult("正在核对战绩与时间线…")
      try {
        const response = await fetch("/adc-local/review", {
          method:"POST", headers:{"Content-Type":"application/json"},
          body:JSON.stringify({demo, player:data.get("player") || "", text:data.get("text"),
            coach:data.has("coach")})
        })
        setResult(response.ok ? await response.text() : "复盘未完成，请检查本地服务和输入。")
      } catch {
        setResult("请启动本地复盘服务。")
      } finally { setBusy(false) }
    }}>
      <label><input type="checkbox" checked={demo} onChange={event=>setDemo(event.target.checked)}/> 模拟对局</label>
      {!demo && <input name="player" placeholder="玩家名#标签" required/>}
      <textarea style={{padding:14,color:"#112532",background:"#f3faf9"}} name="text" maxLength={300}
        defaultValue="我玩 ADC 对线领先，为什么还是输了？" required/>
      <label><input type="checkbox" name="coach"/> 本地模型选择录像检查项</label>
      <button disabled={busy} style={{background:"#94dfcb",color:"#102e39",padding:12,borderRadius:8}}>开始复盘</button>
    </form>
    <article aria-live="polite" style={{whiteSpace:"pre-wrap",marginTop:24}}>{result}</article>
  </main>
}
