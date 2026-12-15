import type { WorkbenchTimeline, WorkbenchRecentSummary } from "./model"

const lanes = {TOP:"上路", JUNGLE:"打野", MIDDLE:"中路", BOTTOM:"下路", UTILITY:"辅助"}
type Lane = keyof typeof lanes
const aliases: Record<string,Lane> = {
  上单:"TOP",上路:"TOP",打野:"JUNGLE",中路:"MIDDLE",中单:"MIDDLE",
  下路:"BOTTOM",射手:"BOTTOM",adc:"BOTTOM",辅助:"UTILITY",辅位:"UTILITY",软辅:"UTILITY",
}
export type Scope = {
  count:number
  roles:Lane[]
  excluded:Lane[]
  start:number
  end:number
  focus:"survival"|"vision"|"economy"|"laning"|"overall"
  result:"all"|"win"|"loss"
  caveat:string
}
export const initial:Scope = {count:10,roles:[],excluded:[],start:0,end:0,focus:"overall",result:"all",caveat:""}
const numberPattern = "[0-9零〇一二两三四五六七八九十]+"
function numeral(value:string) {
  const normalized = value.replaceAll("两","二").replaceAll("〇","零")
  if (/^\d+$/.test(normalized)) return Number(normalized)
  const digit = (char:string) => "零一二三四五六七八九".indexOf(char)
  if (/^[一二三四五六七八九]?十[一二三四五六七八九]?$/.test(normalized)) {
    const [high,low] = normalized.split("十")
    return (high ? digit(high) : 1)*10 + (low ? digit(low) : 0)
  }
  return normalized.length===1 ? digit(normalized) : -1
}

export function parseInquiry(input:string, prior?:Scope) {
  const text=input.normalize("NFKC").toLowerCase().replace(/\s+/g,"")
  const reset=/重来|重新开始|清空条件|换个话题/.test(text)
  const base=reset ? initial : prior ?? initial
  const scope={...base}
  const count=text.match(new RegExp("("+numberPattern+")[局场把]"))?.[1]
  if(count) scope.count=numeral(count)
  const range=text.match(new RegExp("("+numberPattern+")(?:分钟|分)?(?:到|至|[-~—])("+numberPattern+")(?:分钟|分)"))
  const early=text.match(new RegExp("前("+numberPattern+")分钟"))
  if(range){scope.start=numeral(range[1]!);scope.end=numeral(range[2]!)}
  else if(early){scope.start=0;scope.end=numeral(early[1]!)}
  else if(/全程|全场|整局/.test(text)){scope.start=0;scope.end=0}
  else if(/中期/.test(text)){scope.start=15;scope.end=25}
  else if(/前期|对线期/.test(text)){scope.start=0;scope.end=15}
  if(/全位置|所有位置|不限位置/.test(text)){scope.roles=[];scope.excluded=[]}
  const included:Lane[]=[]
  const excluded:Lane[]=[]
  for(const clause of text.split(/[，,。；;]|(?=只看|只算|排除|去掉|不算|不看)/)){
    if(/对面|敌方|被打野/.test(clause))continue
    for(const match of clause.matchAll(new RegExp(Object.keys(aliases).join("|"),"g"))){
      const lane=aliases[match[0]]!
      const target=/排除|去掉|不算|不看|忽略|剔除|除去|拿掉|别算|除.+外|刨去|撇开/.test(clause)?excluded:included
      if(!target.includes(lane))target.push(lane)
    }
  }
  if(included.length){scope.roles=included;scope.excluded=[]}
  if(excluded.length)scope.excluded=[...new Set([...scope.excluded,...excluded])]
  if(/只看赢|只算赢|胜局|赢局/.test(text))scope.result="win"
  if(/只看输|只算输|败局|输局/.test(text))scope.result="loss"
  if(/全部对局|不分胜负|胜负局|赢局.*输局|输局.*赢局/.test(text))scope.result="all"
  const positive=text.replace(/(?:别看|不看|不用看|忽略|不要看|排除|不是|没有|没)(死亡|经济|视野|送|白给|暴毙|补刀)/g,"")
  const death=/死亡|死了|阵亡|掉点|白给|暴毙|蒸发|黑屏|泉水|送人头|开送|在送|总送|开始送|被抓|被秒|躺地|灰屏|看电视|防抓|送了几次/.test(positive)
  const economy=/补刀|经济|发育|吃钱|坐牢|刀数/.test(positive)
  const vision=/视野|插眼|做眼/.test(positive)
  if(death||economy||vision||/对线|胜率|战绩|胜负/.test(positive)){
    scope.focus=death?"survival":economy?"economy":vision?"vision":/胜率|战绩|胜负/.test(positive)?"overall":"laning"
    scope.caveat=""
  }
  if(/赢线|优势|打穿|被抓|白给|掉点|被秒|养爹|被养猪|坐牢|断节奏|太独|逛街|单走/.test(positive)){
    scope.caveat="只能核对可见事件，不能确认对线优势、被抓、脱队或死亡责任。"
  }
  const action=/忘掉|取消目标|清除目标|删除目标/.test(text)?"forget":
    /进步|训练进展|训练目标|毛病改|有改善|练得|练的怎么样|好转|改了没|上次.*怎么样/.test(text)?"progress":
    /记一下|记住|就练|设为目标|保存目标/.test(text)?"save":"inspect"
  let issue=""
  if(/别记|不用记|不要记|不要保存|别保存|不要取消|别取消|不要忘|别忘|不用保存/.test(text))issue="未变更训练记录。"
  else if(scope.count<5||scope.count>20)issue="支持最近 5 至 20 局，请调整场次。"
  else if(scope.start<0||scope.end>120||((range||early)&&scope.start>=scope.end))issue="请写明有效区间，例如 15 到 25 分钟。"
  else if(/送了?条?龙|送塔|送大龙|对面.*送|敌方.*送/.test(text))issue="这是资源或对手事件，现有个人记录无法判断归属。请指定自己的死亡或胜负。"
  else if([death,economy,vision].filter(Boolean).length>1)issue="请先选一个指标，死亡、经济或视野。其余可以接着问。"
  else if(scope.roles.length&&scope.roles.every(role=>scope.excluded.includes(role)))issue="筛选后没有位置，请指定其他分路或全位置。"
  else if(/太独|逛街|养爹|断节奏|被养猪/.test(text)&&!death)issue="需要队友位置或击杀参与信息。可以先问中期死亡或分路胜负。"
  else if(!prior && /^(那|再|这个|那个|上次|还是).{0,5}[呢吗？?]$/.test(text)&&action==="inspect")issue="还没有上文，请先指定要核对的指标。"
  else if(/没送|没有送|不是.*送/.test(text)&&!death&&!economy&&!vision)issue="不会把没送当成频繁死亡。想核对胜负还是经济？"
  else if(/英雄|战士|坦克|法师|匹配赛|灵活组排|大乱斗|昨天|上周|本周/.test(text)&&action==="inspect")issue="当前仅支持已有单双排记录按位置、胜负和时段核对，请调整条件。"
  else if(/送/.test(text)&&!death&&!economy&&!vision)issue="你说的送是指自己死亡，还是丢失资源？"
  else if(!death&&!economy&&!vision&&!included.length&&!excluded.length&&!range&&!early&&!/复盘|表现|状态|胜率|胜负|战绩|对线|分析|最近|中期|全位置|前期|全场|全程|赢局|输局|重来|全部对局/.test(text)&&action==="inspect")issue="请说明要查的比赛指标，例如中路前十五分钟死亡。"
  return {scope,action,issue,local:!!(prior||scope.focus!=="overall"||included.length||excluded.length||scope.end||scope.result!=="all"||/胜率|胜负|战绩/.test(text))}
}

export function describe(scope:Scope){
  const names=(roles:Lane[])=>roles.map(role=>lanes[role]).join("、")
  return ["近"+scope.count+"局",names(scope.roles)||"全位置",scope.excluded.length?"排除"+names(scope.excluded):"",
    scope.result==="all"?"":scope.result==="win"?"胜局":"败局",
    scope.end?scope.start+"–"+scope.end+"分钟（不含终点）":"全场",
    {survival:"死亡",overall:"胜负",economy:"经济",vision:"视野",laning:"对线"}[scope.focus]].filter(Boolean).join(" · ")
}

export function investigate(scope:Scope,timeline?:WorkbenchTimeline,summary?:WorkbenchRecentSummary){
  const empty=(message:string)=>({message,rows:[] as {id:string,value:number}[]})
  if(!timeline||timeline.matchesTruncated||timeline.matches.length<scope.count)
    return empty("记录不足，请先发起覆盖至少 "+scope.count+" 局的完整复盘。")
  const pool=timeline.matches.slice(0,scope.count)
  const matches=pool.filter(match=>match.includedInAggregate &&
    (!scope.roles.length||scope.roles.includes(match.role as Lane))&&!scope.excluded.includes(match.role as Lane)&&
    (scope.result==="all"||match.win===(scope.result==="win")))
  if(!matches.length)return empty("这个范围没有可用比赛，请放宽分路或胜负条件。")
  const wins=matches.filter(match=>match.win).length
  const caption="已有记录中符合条件 "+matches.length+" 局，"+wins+" 胜 "+(matches.length-wins)+" 负，胜率 "+(wins*100/matches.length).toFixed(1)+"%。"
  if(scope.focus==="overall")return empty(caption+" 核对 "+matches[0]!.matchId)
  if(scope.focus==="vision"||scope.focus==="economy"){
    if(!summary||scope.end||matches.length!==timeline.matches.length||summary.gamesAnalyzed!==matches.length)
      return empty("只有整份报告的汇总值，缺少此筛选范围的逐局指标。请重置条件后查询。")
    return empty(caption+(scope.focus==="vision"?"场均视野分 "+summary.averages.visionScore:"每分钟经济 "+summary.averages.goldPerMinute)+"。"+scope.caveat)
  }
  if(scope.focus==="laning"&&!scope.end)return empty("请指定对线指标，例如前十五分钟死亡。")
  const rows=matches.filter(match=>match.timelineStatus==="available"&&!match.eventsTruncated&&
    match.gameDurationSeconds>scope.start*60).map(match=>({
    id:match.matchId,value:match.events.filter(event=>event.eventKind==="death"&&
      event.atSeconds>=scope.start*60&&(!scope.end||event.atSeconds<scope.end*60)).length
  })).sort((left,right)=>right.value-left.value)
  const total=rows.reduce((sum,row)=>sum+row.value,0)
  const detail=rows.length?"可核实 "+rows.length+" 局，死亡合计 "+total+" 次。核对 "+
    rows.slice(0,3).map(row=>row.id+"（"+row.value+" 次）").join("、"):"无完整时间线，无法统计死亡。"
  const missing=matches.length-rows.length
  return {rows,message:caption+detail+(missing?"。缺失、截断或未进入时段的 "+missing+" 局未计入死亡统计。":"")+scope.caveat}
}
