import { expect,it,vi,afterEach } from "vitest"
import { render,fireEvent,screen,waitFor,cleanup } from "@testing-library/react"
import { GeneralReview } from "./GeneralReview"
import type { WorkbenchTimeline } from "../workbench/model"

afterEach(()=>{cleanup();vi.unstubAllGlobals()})
const timeline:WorkbenchTimeline={source:"riot_match_v5_timeline",timelineStatus:"available",totalMatches:10,projectedMatches:10,matchesTruncated:false,
  matches:Array.from({length:10},(_,index)=>({matchId:"KR_"+index,championName:"测试",role:"TOP",win:false,gameDurationSeconds:1800,includedInAggregate:true,
    timelineStatus:"available",eventsTruncated:false,totalEvents:0,projectedEvents:0,events:[]}))}
function ask(question:string){
  fireEvent.change(screen.getByRole("textbox"),{target:{value:question}})
  fireEvent.submit(screen.getByRole("form"))
}
it("requires confirmation, reads the persisted projection after remount and blocks observation writes",async()=>{
  const refresh=vi.fn()
  const conversation_id="11111111-1111-4111-8111-111111111111"
  const candidate_id="22222222-2222-4222-8222-222222222222"
  const send=vi.fn(async (url:string)=>Response.json({conversation_id,candidate_id,candidate_kind:"training_plan",target_scope:"owner_player",status:url.endsWith("accept")?"accepted":"pending"}))
  vi.stubGlobal("fetch",send)
  const props={token:"csrf",refresh,timeline,profile:"personal"}
  const first=render(<GeneralReview {...props} training={undefined}/>)
  ask("十局前十五分钟死亡")
  ask("就练这个，记一下")
  expect(send).not.toHaveBeenCalled()
  fireEvent.click(screen.getByText("确认保存并替换当前目标"))
  await waitFor(()=>expect(refresh).toHaveBeenCalledTimes(1))
  expect(send).toHaveBeenCalledTimes(3)
  first.unmount()
  const second=render(<GeneralReview {...props} training={{mode:"personal",planId:candidate_id,title:"训练",objective:"控制死亡"}}/>)
  ask("上次那个毛病改了吗")
  expect(screen.getByRole("status").textContent).toContain("控制死亡")
  ask("取消目标")
  fireEvent.click(screen.getByText("确认停止计划"))
  await waitFor(()=>expect(refresh).toHaveBeenCalledTimes(2))
  second.unmount()
  render(<GeneralReview {...props} profile="other" training={{mode:"learning_observation",readOnly:true,noteCode:"public_observed_read_only"}}/>)
  ask("记住这个")
  expect(screen.getByRole("status").textContent).toContain("只读")
  expect(send).toHaveBeenCalledTimes(6)
})
