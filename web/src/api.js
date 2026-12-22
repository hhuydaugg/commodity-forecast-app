// Gọi phần lõi đang chạy trên cùng máy. Lỗi luôn là Error có câu tiếng Việt đọc được.

const LOST = 'Phần lõi của ứng dụng không phản hồi. Đóng rồi mở lại ứng dụng.'

async function send(method, url, body) {
  const isForm = body instanceof FormData
  let reply
  try {
    reply = await fetch(url, {
      method,
      headers: body && !isForm ? { 'Content-Type': 'application/json' } : undefined,
      body: isForm ? body : body && JSON.stringify(body),
    })
  } catch {
    throw new Error(LOST)
  }
  if (reply.ok) return reply
  const { error } = await reply.json().catch(() => ({}))
  throw new Error(error || LOST)
}

export const get = async (url) => (await send('GET', url)).json()
export const post = async (url, body) => (await send('POST', url, body)).json()
export const remove = async (url) => (await send('DELETE', url)).json()

/** Việc chạy lâu: gọi onStage với từng bước, trả về kết quả cuối. */
export async function job(url, body, onStage) {
  const reply = await send('POST', url, body)
  const reader = reply.body.pipeThrough(new TextDecoderStream()).getReader()
  let rest = ''
  for (;;) {
    const { done, value } = await reader.read().catch(() => ({ done: true }))
    if (done) throw new Error(LOST)
    const lines = (rest + value).split('\n')
    rest = lines.pop()
    for (const line of lines.filter(Boolean)) {
      const message = JSON.parse(line)
      if (message.error) throw new Error(message.error)
      if ('result' in message) return message.result
      onStage(message.stage)
    }
  }
}

export const templateUrl = '/api/customers/template'
export const wordUrl = (kind, cid) => `/api/word/${kind}/${cid}`
