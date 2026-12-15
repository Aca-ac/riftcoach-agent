import { expect, it } from "vitest"
import { investigate, parseInquiry } from "./inquiry"
import type { WorkbenchTimeline } from "./model"

it.each(["掉点","黑屏","回泉水","蒸发","白给","看电视","暴毙","被抓","灰屏","送人头"])("interprets %s as a hypothesis",word=>{
  const query=parseInquiry("最近十局中期"+word)
  expect(query.issue).toBe("")
  expect(query.scope).toMatchObject({focus:"survival",start:15,end:25})
})
it("keeps constraints without growing history",()=>{
  let query=parseInquiry("近二十局只看上单和中单，十五到二十五分钟白给")
  for(let index=0;index<100;index++)query=parseInquiry("排除中单",query.scope)
  expect(query.scope).toMatchObject({roles:["TOP","MIDDLE"],excluded:["MIDDLE"],count:20,start:15,end:25,focus:"survival"})
  expect(JSON.stringify(query.scope).length).toBeLessThan(220)
})
it.each(["送了条龙","对面一直送","我没送","我是不是太独","战士和坦克胜率","最近四把","25到10分钟死亡","经济和死亡"])("clarifies %s",input=>{
  expect(parseInquiry(input).issue).not.toBe("")
})
it("handles negation and progress",()=>{
  expect(parseInquiry("不看死亡，只看经济").scope.focus).toBe("economy")
  expect(parseInquiry("上次那个毛病改了吗").action).toBe("progress")
})
it("counts interval start only and distinguishes zero, truncated and missing",()=>{
  const timeline:WorkbenchTimeline={source:"riot_match_v5_timeline",timelineStatus:"partial",totalMatches:5,projectedMatches:5,matchesTruncated:false,
    matches:Array.from({length:5},(_,index)=>({matchId:"KR_"+index,championName:"测试",role:index===4?"UTILITY":"TOP",win:false,gameDurationSeconds:1800,includedInAggregate:true,
    timelineStatus:index===2?"unavailable":"available",eventsTruncated:index===3,totalEvents:index===0?2:0,projectedEvents:index===0?2:0,
    events:index===0?[900,1500].map(atSeconds=>({atSeconds,eventKind:"death",phase:"mid",label:"测试"})):[]}))}
  const result=investigate(parseInquiry("近五局去掉辅助中期死亡").scope,timeline)
  expect(result.rows).toEqual([{id:"KR_0",value:1},{id:"KR_1",value:0}])
  expect(result.message).toContain("未计入")
})
