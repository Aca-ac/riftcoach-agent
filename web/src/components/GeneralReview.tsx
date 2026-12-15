import { useRef, useState } from "react"
import { ApiClient } from "../api/client"
import type { WorkbenchTraining } from "../workbench/model"

export function progressText(training?: WorkbenchTraining) {
  if (training?.mode === "learning_observation") return "公开观察仅供学习，不能评价个人训练。"
  if (!training) return "未读取到个人训练计划，无法判断进展。"
  const metric = training.metric
  if (!metric || !metric.sampleCount || metric.current === undefined || metric.trend === "insufficient_data")
    return "当前目标「" + training.objective + "」缺少可比较的记录，暂时无法判断进展。"
  const direction = {improving:"改善", declining:"下降", stable:"稳定"}[metric.trend]
  return "目标「" + training.objective + "」已有 " + metric.sampleCount + " 个样本，当前值 " +
    metric.current + "，记录趋势为" + direction + "。仅反映已保存的训练记录。"
}

function receipt(value: unknown, parent?: string) {
  if (!value || typeof value !== "object" || !("conversation_id" in value)
    || typeof value.conversation_id !== "string"
    || !/^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(value.conversation_id)
    || (parent && parent !== value.conversation_id)) throw new Error("Invalid conversation")
  return value.conversation_id
}

export async function submitReview(client: ApiClient, profile: string, csrfToken: string,
  question: string, count: number, focus: string, key: string) {
  const headers = (suffix: string) => ({csrfToken, idempotencyKey: key + "-" + suffix})
  const conversation = await client.postJson("/conversations", {player_profile_id: profile},
    value => receipt(value), headers("conversation"))
  const path = "/conversations/" + conversation
  await client.postJson(path + "/messages", {content: question},
    value => receipt(value, conversation), headers("message"))
  await client.postJson(path + "/reviews/recent", {count, queue: 420, focus}, value => {
    receipt(value, conversation)
    if (!value || typeof value !== "object" || !("task_id" in value) || !value.task_id)
      throw new Error("Missing task")
    return value.task_id
  }, headers("review"))
}

import { describe, investigate, parseInquiry, type Scope } from "../workbench/inquiry"
import type { WorkbenchTimeline, WorkbenchRecentSummary } from "../workbench/model"

export function GeneralReview({profile, token, refresh, training, timeline, summary}: {
  training: WorkbenchTraining | undefined
  timeline?: WorkbenchTimeline | undefined
  summary?: WorkbenchRecentSummary | undefined
  profile: string
  token: string
  refresh: () => void
}) {
  const [question, setQuestion] = useState("帮我复盘最近十局")
  const [prior, remember] = useState<Scope>()
  const [answer, respond] = useState("")
  const [busy, setBusy] = useState(false)
  const [confirming, confirmChange] = useState(false)
  const retry = useRef<{text:string, key:string} | null>(null)
  const text = question.trim()
  const {scope,action,issue,local} = parseInquiry(text, prior)
  const personal = training?.mode !== "learning_observation"
  const inspect = local && action === "inspect"
  const invalid = !text || !!issue
  const reset = () => {
    remember(undefined)
    confirmChange(false)
    respond("")
    setQuestion("")
  }
  async function submit(full=false) {
    if (busy || !text) return
    if (!full && issue) return respond(issue)
    if (!full && action==="inspect" && inspect && !timeline) return respond("尚无可核对的时间线，请先发起全位置复盘。")
    if (!full && action === "progress") return respond(progressText(training))
    if (!full && action !== "inspect" && !personal) return respond("公开观察只读，不能修改个人训练。")
    if (!full && inspect) {
      remember(scope)
      return respond(investigate(scope,timeline,summary).message)
    }
    if (full && (scope.count<5 || scope.count>20)) return respond("请指定 5 至 20 局。")
    if(!full && (action==="save"||action==="forget")&&!confirming){
      if(action==="forget" && (training?.mode!=="personal"||!training.planId))return respond("没有可取消的个人计划。")
      if(action==="save" && (!prior||scope.focus!=="survival"))return respond("请先核对死亡记录，再说记住这个目标。")
      confirmChange(true)
      return respond(action==="forget"?"再次确认将停止当前计划，历史仍保留。":"再次确认将保存以下范围的减少死亡目标并替换旧计划。"+describe(scope))
    }
    const request = full ? "帮我复盘最近"+scope.count+"局" : text
    const identity = JSON.stringify([request,scope,full])
    if (retry.current?.text !== identity) retry.current = {text:identity, key:crypto.randomUUID()}
    const key=retry.current.key
    setBusy(true)
    try {
      if (!full && action !== "inspect") {
        if(action==="forget") {
          if(training?.mode!=="personal"||!training.planId)return respond("没有可取消的个人计划。")
          await savePlan(profile,token,key,{action:"abandon",plan_id:training.planId})
          retry.current=null
          confirmChange(false)
          respond("已停止当前计划，保留历史记录。")
          refresh()
          return
        }
        if(!prior || scope.focus!=="survival")return respond("请先核对死亡记录，再说记住这个目标。")
        const result=investigate(scope,timeline,summary)
        if(!result.rows.length)return respond(result.message)
        const baseline=result.rows.reduce((sum,row)=>sum+row.value,0)/result.rows.length
        const value={action:"activate",title:"减少可避免的死亡",
          objective:describe(scope)+"，复查死亡前的位置。基线 "+result.rows.reduce((sum,row)=>sum+row.value,0)+" 次 / "+result.rows.length+" 局。",
          metrics:[{metric_key:scope.start===0&&scope.end===15?"deaths_before_15":"deaths_"+scope.start+"_"+scope.end,direction:"decrease",unit:"count",baseline}]}
        await savePlan(profile,token,key,value)
        respond("训练计划已保存，后续可问训练进展。")
      } else {
        await submitReview(new ApiClient(),profile,token,request,scope.count,full?"overall":scope.focus,key)
        respond("已提交，等待审核。")
      }
      retry.current=null
      confirmChange(false)
      refresh()
    } catch { respond("尚未确认保存或提交，请检查登录状态和权限后重试。") }
    finally { setBusy(false) }
  }
  return <form className="panel" aria-label="通用复盘" style={{display:"flex",flexWrap:"wrap",gap:12,alignItems:"center",minWidth:0}}
    onSubmit={event=>{event.preventDefault();void submit()}}>
    <label style={{flex:"1 1 260px",minWidth:0}}>复盘问题 <input style={{boxSizing:"border-box",width:"100%",color:"#102432",background:"#f4fbff",padding:10}} required maxLength={500} value={question} disabled={busy}
      placeholder="例如：最近十局中期掉点几次？" onChange={event=>{setQuestion(event.target.value);respond("");confirmChange(false)}} /></label>
    <p>{action==="progress"?"读取当前玩家训练记录":issue||describe(scope)}</p>
    <button type="submit" style={{background:"#98ead5",color:"#102432",padding:10}} disabled={!text||busy}>
      {action==="progress"?"查看训练记录":action==="save"?(confirming?"确认保存并替换当前目标":"预览目标"):action==="forget"?(confirming?"确认停止计划":"管理目标"):inspect||invalid?"核对记录":"发起复盘"}</button>
    {inspect && !invalid && <button disabled={busy} type="button" onClick={()=>void submit(true)}>另发全位置复盘（不含筛选）</button>}
    {prior && <button type="button" disabled={busy} onClick={reset}>重置条件</button>}
    <span role="status" style={{width:"100%",overflowWrap:"anywhere"}}>{busy?"正在提交…":answer}</span>
  </form>
}

async function savePlan(profile:string,csrfToken:string,key:string,value:object){
  const client=new ApiClient()
  const conversation=await client.postJson("/conversations",{player_profile_id:profile},
    raw=>receipt(raw),{csrfToken,idempotencyKey:key+"-conversation"})
  const validate=(raw:unknown)=>{
    receipt(raw,conversation)
    const row=raw as Record<string,unknown>
    if(row.candidate_kind!=="training_plan"||row.target_scope!=="owner_player"||
      typeof row.candidate_id!=="string"||!/^[a-f0-9-]{36}$/i.test(row.candidate_id))throw new Error("Invalid training candidate")
    return {id:row.candidate_id,status:row.status}
  }
  const candidate=await client.postJson("/conversations/"+conversation+"/memory-candidates",
    {target_scope:"owner_player",candidate_kind:"training_plan",memory_key:"active_plan",operation:"set",proposal_payload:{value}},
    validate,{csrfToken,idempotencyKey:key+"-plan"})
  if(candidate.status==="accepted")return
  if(candidate.status!=="pending")throw new Error("Plan unavailable")
  const response=await fetch("/api/memory-candidates/"+candidate.id+"/accept",{
    method:"POST",credentials:"same-origin",redirect:"error",headers:{"X-CSRF-Token":csrfToken}})
  if(!response.ok)throw new Error("Plan not confirmed")
  const accepted=validate(await response.json())
  if(accepted.status!=="accepted"||accepted.id!==candidate.id)throw new Error("Plan not confirmed")
}
