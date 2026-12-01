import { GoogleGenAI, type Content } from "@google/genai";

type Provider = "gemini" | "openai-compatible";
type GeminiClient = { provider: "gemini"; client: GoogleGenAI; model: string };
type CompatibleClient = { provider: "openai-compatible"; apiKey: string; baseUrl: string; model: string };
export type AIClient = GeminiClient | CompatibleClient;

export type AISource = { title: string; url: string };

function config() {
  const provider = (process.env.AI_PROVIDER ?? "gemini") as Provider;
  const apiKey = process.env.AI_API_KEY ?? (provider === "gemini" ? process.env.GEMINI_API_KEY ?? process.env.OPENAI_API_KEY : process.env.OPENAI_API_KEY);
  if (!apiKey) throw new Error("AI_API_KEY is not configured.");
  if (provider !== "gemini" && provider !== "openai-compatible") throw new Error(`Unsupported AI_PROVIDER: ${process.env.AI_PROVIDER}`);
  return { provider, apiKey };
}

export function createAIClient(): AIClient {
  const { provider, apiKey } = config();
  if (provider === "gemini") return { provider, client: new GoogleGenAI({ apiKey }), model: process.env.AI_MODEL ?? "gemini-3.8-flash" };
  return { provider, apiKey, baseUrl: (process.env.AI_BASE_URL ?? "https://api.openai.com/v1").replace(/\/$/, ""), model: process.env.AI_MODEL ?? "gpt-4.1-mini" };
}

export function isAIConfigured() {
  return Boolean(process.env.AI_API_KEY ?? process.env.GEMINI_API_KEY ?? process.env.OPENAI_API_KEY);
}

function historyContents(history: Array<{ role: "user" | "assistant"; content: string }>): Content[] {
  return history.map((turn) => ({ role: turn.role === "assistant" ? "model" : "user", parts: [{ text: turn.content }] }));
}

async function compatibleJson(client: CompatibleClient, systemInstruction: string, input: unknown, history: Array<{ role: "user" | "assistant"; content: string }>) {
  const response = await fetch(`${client.baseUrl}/chat/completions`, {
    method: "POST",
    headers: { Authorization: `Bearer ${client.apiKey}`, "Content-Type": "application/json" },
    body: JSON.stringify({
      model: client.model,
      response_format: { type: "json_object" },
      messages: [
        { role: "system", content: `${systemInstruction}\nReturn valid JSON only.` },
        ...history.map((turn) => ({ role: turn.role === "assistant" ? "assistant" : "user", content: turn.content })),
        { role: "user", content: JSON.stringify(input) },
      ],
    }),
    signal: AbortSignal.timeout(45_000),
  });
  if (!response.ok) throw new Error(`AI provider returned ${response.status}.`);
  const payload = await response.json() as { choices?: Array<{ message?: { content?: string } }> };
  const text = payload.choices?.[0]?.message?.content;
  if (!text) throw new Error("AI provider returned an empty response.");
  return text;
}

export async function generateAIJson(
  client: AIClient,
  systemInstruction: string,
  input: unknown,
  schema: Record<string, unknown>,
  history: Array<{ role: "user" | "assistant"; content: string }> = [],
): Promise<string> {
  if (client.provider === "openai-compatible") return compatibleJson(client, systemInstruction, input, history);
  const response = await client.client.models.generateContent({
    model: client.model,
    contents: [...historyContents(history), { role: "user", parts: [{ text: JSON.stringify(input) }] }],
    config: { systemInstruction, responseMimeType: "application/json", responseJsonSchema: schema, temperature: 0.2, httpOptions: { timeout: 45_000 } },
  });
  if (!response.text) throw new Error("Gemini returned an empty response.");
  return response.text;
}

export async function searchWithAI(client: AIClient, systemInstruction: string, input: unknown): Promise<{ evidence: string; sources: AISource[] }> {
  if (client.provider !== "gemini") return { evidence: "", sources: [] };
  const response = await client.client.models.generateContent({
    model: client.model,
    contents: JSON.stringify(input),
    config: { systemInstruction, tools: [{ googleSearch: {} }], temperature: 0.1, httpOptions: { timeout: 45_000 } },
  });
  const evidence = response.text?.trim() ?? "";
  const sources = (response.candidates?.[0]?.groundingMetadata?.groundingChunks ?? [])
    .flatMap((chunk) => chunk.web?.uri ? [{ title: chunk.web.title ?? new URL(chunk.web.uri).hostname, url: chunk.web.uri }] : [])
    .filter((source, index, all) => all.findIndex((item) => item.url === source.url) === index);
  return { evidence, sources };
}
