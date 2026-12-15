import { expect, it, vi } from "vitest"
import { ApiClient } from "../api/client"
import { submitReview } from "./GeneralReview"

it("binds the question and ranked review to one conversation", async () => {
  const conversation_id = "11111111-1111-4111-8111-111111111111"
  const send = vi.fn(async (_url: RequestInfo | URL, _init?: RequestInit) =>
    Response.json({conversation_id, task_id: "task"}))
  await submitReview(new ApiClient({ fetcher: send }), "profile", "csrf", "复盘最近十局", 10, "overall", "trial")
  expect(send.mock.calls).toHaveLength(3)
  expect(send.mock.calls[2]?.[0]).toContain(conversation_id + "/reviews/recent")
  expect(JSON.parse(String(send.mock.calls[2]?.[1]?.body))).toEqual({count:10,queue:420,focus:"overall"})
})
