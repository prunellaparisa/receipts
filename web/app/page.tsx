"use client";

import { useState } from "react";
import Markdown from "react-markdown";

const API_URL = process.env.NEXT_PUBLIC_API_URL;
if (!API_URL) throw new Error("NEXT_PUBLIC_API_URL is not set");

type Source = { id: number; title: string; url: string };
type Result =
  | { state: "loading" }
  | { state: "answered"; answer: string; sources: Source[] }
  | { state: "failed"; title: string; detail: string };

const EXAMPLES = [
  "How long do I have to get a refund?",
  "When do creators get paid?",
  "What does error E-4012 mean?",
];

function failure(status?: number): Result {
  if (status === 429)
    return {
      state: "failed",
      title: "Slow down, bestie",
      detail: "That’s a lot of questions at once. Wait a minute, then ask again.",
    };
  if (status === 503)
    return {
      state: "failed",
      title: "Too busy right now",
      detail: "Lots of people are asking at once. Try again in a minute.",
    };
  return {
    state: "failed",
    title: "No answer came back",
    detail: "Something broke on our side, or your connection dropped. Try asking again.",
  };
}

async function ask(question: string): Promise<Result> {
  try {
    const response = await fetch(`${API_URL}/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    if (!response.ok) return failure(response.status);
    const { answer, sources } = await response.json();
    return { state: "answered", answer, sources };
  } catch {
    return failure();
  }
}

function Answer({ text, sources }: { text: string; sources: Source[] }) {
  // Turns [1] into a link to #source-1, which the `a` renderer below swaps for the real URL.
  const linked = text.replace(/\[(\d+)\]/g, (cite, n) =>
    sources.some((s) => s.id === Number(n)) ? `[${n}](#source-${n})` : cite,
  );
  return (
    <div className="answer text-[1.0625rem] leading-relaxed">
      <Markdown
        // The answer is untrusted: no images (they could phone home), and only our own source links work.
        disallowedElements={["img"]}
        components={{
          a({ href, children }) {
            const source = sources.find((s) => href === `#source-${s.id}`);
            if (!source) return <>{children}</>;
            return (
              <a
                href={source.url}
                target="_blank"
                rel="noreferrer"
                aria-label={`Source ${source.id}: ${source.title}`}
                className="ml-0.5 rounded-sm bg-canary px-1 text-sm font-semibold tabular-nums hover:bg-ink hover:text-paper"
              >
                [{source.id}]
              </a>
            );
          },
        }}
      >
        {linked}
      </Markdown>
    </div>
  );
}

function Sources({ sources }: { sources: Source[] }) {
  return (
    <section className="mt-8 border-t-2 border-dashed border-ink pt-5">
      <h2 className="font-bold">Sources</h2>
      <ul className="mt-2">
        {sources.map((s) => (
          <li key={s.id}>
            <a
              href={s.url}
              target="_blank"
              rel="noreferrer"
              className="flex items-baseline gap-2 py-1.5 decoration-2 underline-offset-4 hover:underline"
            >
              <span>{s.title}</span>
              <span aria-hidden className="min-w-4 flex-1 border-b-2 border-dotted border-faded" />
              <span className="font-semibold tabular-nums">[{s.id}]</span>
            </a>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function Home() {
  const [question, setQuestion] = useState("");
  const [asked, setAsked] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const loading = result?.state === "loading";

  async function submit(text: string) {
    const q = text.trim();
    if (!q || loading) return;
    setQuestion(q);
    setAsked(q);
    setResult({ state: "loading" });
    setResult(await ask(q));
  }

  return (
    <main className="mx-auto w-full max-w-2xl px-5 pt-12 pb-20 sm:pt-20">
      <h1 className="wordmark text-[clamp(2.5rem,11vw,5rem)] leading-none">Receipts</h1>
      <p className="mt-4 text-lg">Ask about Yap. Every answer shows its sources.</p>

      <form
        className="mt-8"
        onSubmit={(e) => {
          e.preventDefault();
          submit(question);
        }}
      >
        <label htmlFor="question" className="font-semibold">
          Your question
        </label>
        <div className="mt-2 flex flex-col gap-3 sm:flex-row">
          <input
            id="question"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            maxLength={500}
            required
            autoComplete="off"
            className="min-w-0 flex-1 rounded-lg border-2 border-ink bg-paper px-4 py-3 text-lg"
          />
          <button
            disabled={loading}
            className="rounded-lg bg-ink px-8 py-3 text-lg font-bold text-paper hover:bg-ink/85 disabled:cursor-wait disabled:bg-faded"
          >
            Ask
          </button>
        </div>
      </form>

      {!result && (
        <ul className="mt-6 flex flex-col items-start gap-1">
          {EXAMPLES.map((example) => (
            <li key={example}>
              <button
                onClick={() => submit(example)}
                className="cursor-pointer py-1 text-left underline decoration-2 underline-offset-4 hover:decoration-4"
              >
                {example}
              </button>
            </li>
          ))}
        </ul>
      )}

      <div aria-live="polite" aria-busy={loading}>
        {result && (
          <div className="mt-12">
            <div aria-hidden className="h-3 rounded-full bg-ink" />
            <div className="mx-3 -mt-1.5 overflow-hidden sm:mx-6">
              <article
                key={result.state}
                className={`paper bg-paper px-6 pt-9 pb-12 sm:px-9 ${result.state === "failed" ? "paper-ending" : ""}`}
              >
                <p className="mb-5 text-xl leading-snug font-bold wrap-anywhere">{asked}</p>
                {result.state === "loading" && <p className="text-faded">Checking the receipts…</p>}
                {result.state === "answered" && (
                  <>
                    <Answer text={result.answer} sources={result.sources} />
                    {result.sources.length > 0 && <Sources sources={result.sources} />}
                  </>
                )}
                {result.state === "failed" && (
                  <>
                    <p className="wordmark text-2xl">{result.title}</p>
                    <p className="mt-2">{result.detail}</p>
                  </>
                )}
              </article>
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
