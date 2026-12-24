import { Model, Plugin, Provider } from "@opencode/plugin"

interface BloodgateHealth {
  status?: string
  service?: string
  version?: string
  backends?: string[]
}

interface BloodgateModelRow {
  id: string
  name?: string
  display_name?: string
  owned_by?: string
  backend?: string
  context_length?: number
  context_window?: number
  architecture?: {
    input_modalities?: string[]
    output_modalities?: string[]
  }
  top_provider?: {
    context_length?: number
    max_completion_tokens?: number
  }
  supports_thinking?: boolean
  reasoning_effort?: string
  reasoning_efforts?: string[]
}

interface BloodgateModelsResponse {
  data?: BloodgateModelRow[]
}

function normalizeOrigin(raw: string): string {
  return raw.replace(/\/+$/, "").replace(/\/v1$/, "")
}

function normalizeInputModalities(raw: string[] | undefined): string[] {
  const out = new Set<string>(["text"])
  for (const item of raw ?? []) {
    if (item === "image" || item === "pdf" || item === "text") out.add(item)
    else if (item === "file") out.add("pdf")
  }
  return [...out]
}

async function fetchJson<T>(url: string, timeoutMs: number): Promise<T | undefined> {
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), timeoutMs)
  try {
    const res = await fetch(url, {
      headers: { accept: "application/json" },
      signal: ctrl.signal,
    })
    if (!res.ok) return undefined
    return (await res.json()) as T
  } catch {
    return undefined
  } finally {
    clearTimeout(timer)
  }
}

export default Plugin.define({
  id: "bloodgate",
  async setup(ctx) {
    const opts = (ctx.options ?? {}) as Record<string, unknown>
    const origin = normalizeOrigin(
      typeof opts.url === "string" && opts.url.trim()
        ? opts.url.trim()
        : process.env.BLOODGATE_URL?.trim() || "http://127.0.0.1:8787",
    )
    const providerKey =
      typeof opts.providerID === "string" && opts.providerID.trim()
        ? opts.providerID.trim()
        : "bloodgate"
    const providerName =
      typeof opts.name === "string" && opts.name.trim() ? opts.name.trim() : "Bloodgate"
    const pollMs =
      typeof opts.pollMs === "number" && Number.isFinite(opts.pollMs) && opts.pollMs >= 2000
        ? Math.floor(opts.pollMs)
        : 10_000
    const timeoutMs =
      typeof opts.timeoutMs === "number" && Number.isFinite(opts.timeoutMs) && opts.timeoutMs >= 500
        ? Math.floor(opts.timeoutMs)
        : 2_500

    const providerID = Provider.ID.make(providerKey)
    let activeFingerprint = ""
    let activeModels: Model.Info[] = []
    let activeBackends: string[] = []

    const probe = async (): Promise<boolean> => {
      const health = await fetchJson<BloodgateHealth>(`${origin}/health`, timeoutMs)
      if (!health || health.status !== "ok" || health.service !== "bloodgate") {
        if (activeFingerprint === "") return false
        activeFingerprint = ""
        activeModels = []
        activeBackends = []
        return true
      }

      const list = await fetchJson<BloodgateModelsResponse>(`${origin}/v1/models`, timeoutMs * 2)
      const rows = Array.isArray(list?.data) ? list.data : []
      // Base models already expose `reasoning_efforts`; skip synthetic `<model>:<effort>` rows
      // so OpenCode renders clean native effort variants instead of duplicate model entries.
      const baseRows = rows.filter((row) => row?.id && !row.reasoning_effort)
      const backends = Array.isArray(health.backends) ? health.backends : []

      const models: Model.Info[] = baseRows.map((row) => {
        const base = Model.Info.default(providerID, Model.ID.make(row.id))
        const context = row.context_length ?? row.context_window ?? row.top_provider?.context_length ?? 200_000
        const output = row.top_provider?.max_completion_tokens ?? 64_000
        const efforts = Array.isArray(row.reasoning_efforts) ? row.reasoning_efforts : []
        const reasoningSupported = Boolean(row.supports_thinking || efforts.length > 0)

        return {
          ...base,
          modelID: row.id,
          name: row.name ?? row.display_name ?? row.id,
          capabilities: {
            ...base.capabilities,
            tools: true,
            input: normalizeInputModalities(row.architecture?.input_modalities),
            output: ["text"],
            ...(reasoningSupported ? { reasoning: { supported: true } } : {}),
          },
          limit: {
            context,
            output,
          },
          cost: [{ input: 0, output: 0, cache: { read: 0, write: 0 } }],
          variants: efforts.map((effort) => ({
            id: effort,
            body: { reasoning: { effort } },
          })),
        } as Model.Info
      })

      const fingerprint = JSON.stringify({
        backends,
        models: models.map((m) => [m.id, m.name, m.limit?.context, (m.variants ?? []).map((v) => v.id)]),
      })
      if (fingerprint === activeFingerprint) return false

      activeFingerprint = fingerprint
      activeModels = models
      activeBackends = backends
      return true
    }

    await probe()

    await ctx.provider.transform((editor) => {
      if (activeModels.length === 0) {
        editor.remove(providerKey)
        return
      }
      const label =
        activeBackends.length > 0 ? `${providerName} (${activeBackends.join(", ")})` : providerName
      editor.add({
        info: {
          ...Provider.Info.empty(providerID),
          name: label,
          activation: "enabled",
          package: "@opencode/ai/providers/openai-compatible/responses",
          settings: {
            baseURL: `${origin}/v1`,
            apiKey: "bloodgate-local",
          },
        },
        models: activeModels,
      })
    })

    const refresh = async () => {
      const changed = await probe()
      if (changed) await ctx.provider.reload()
    }

    const timer = setInterval(() => {
      void refresh().catch(() => {})
    }, pollMs)
    if (typeof (timer as { unref?: () => void }).unref === "function") {
      ;(timer as { unref: () => void }).unref()
    }

    return () => clearInterval(timer)
  },
})
