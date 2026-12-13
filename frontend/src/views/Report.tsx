import { useState } from "react";
import ReactMarkdown from "react-markdown";
import { api, apiError, type ReportResult } from "../api";
import type { RepoTarget } from "./Analyze";
import { Card, EmptyState, ErrorBox, GhostButton, LoadingList, PrimaryButton, SectionHead, Tag } from "../components/ui";

// The report uses <details> for per-section evidence. react-markdown does not
// render raw HTML, so flatten it for the in-app preview. The downloaded .md
// keeps the original (GitHub and most Markdown viewers render <details>).
const flattenDetails = (md: string) =>
  md.replace(/<details><summary>(.*?)<\/summary>/g, "**$1**").replace(/<\/details>/g, "");

const PROSE =
  "text-sm text-gray-300 leading-relaxed " +
  "[&_h1]:text-2xl [&_h1]:font-bold [&_h1]:text-white [&_h1]:mb-3 " +
  "[&_h2]:text-lg [&_h2]:font-semibold [&_h2]:text-white [&_h2]:mt-8 [&_h2]:mb-2 [&_h2]:pb-1 [&_h2]:border-b [&_h2]:border-gray-800 " +
  "[&_h3]:text-sm [&_h3]:font-semibold [&_h3]:text-cyan-300 [&_h3]:mt-5 [&_h3]:mb-1 " +
  "[&_p]:my-2 [&_ul]:list-disc [&_ul]:pl-5 [&_li]:my-1 [&_strong]:text-gray-100 " +
  "[&_code]:font-mono [&_code]:text-xs [&_code]:bg-gray-800/70 [&_code]:px-1 [&_code]:rounded " +
  "[&_table]:w-full [&_table]:text-xs [&_th]:text-left [&_th]:text-gray-400 [&_th]:py-1 [&_td]:py-1 [&_td]:border-t [&_td]:border-gray-800 " +
  "[&_pre]:bg-[#080d19] [&_pre]:p-3 [&_pre]:rounded [&_pre]:overflow-x-auto";

export default function Report({ target }: { target: RepoTarget }) {
  const [report, setReport] = useState<ReportResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  const generate = async () => {
    setLoading(true);
    setError("");
    try {
      setReport(await api.getReport(target.owner, target.repo));
    } catch (err) {
      setError(apiError(err));
    } finally {
      setLoading(false);
    }
  };

  const download = () => {
    if (!report) return;
    const blob = new Blob([report.markdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${target.owner}-${target.repo}-provenance-report.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const copy = async () => {
    if (!report) return;
    try {
      await navigator.clipboard.writeText(report.markdown);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setError("Could not access the clipboard — use Download instead.");
    }
  };

  return (
    <div className="space-y-5 max-w-4xl mx-auto">
      <Card>
        <SectionHead
          title="Evaluation Report"
          sub={`${target.owner}/${target.repo} — judge, challenges, improvements and architecture in one shareable document.`}
          right={report ? <Tag>{report.overall_score}/100</Tag> : undefined}
        />
        <div className="flex flex-wrap gap-2">
          <PrimaryButton onClick={generate} disabled={loading}>
            {loading ? "Building report…" : report ? "Regenerate" : "Generate report"}
          </PrimaryButton>
          {report && (
            <>
              <GhostButton onClick={download}>Download .md</GhostButton>
              <GhostButton onClick={copy}>{copied ? "Copied" : "Copy Markdown"}</GhostButton>
            </>
          )}
        </div>
        <p className="mt-3 text-[11px] text-gray-500">
          Runs the judge, challenge and improvement stages once each, so it can take a while on a local model.
        </p>
      </Card>

      {loading && <LoadingList rows={4} />}
      {error && !loading && <ErrorBox message={error} onRetry={generate} />}
      {!report && !loading && !error && (
        <EmptyState title="No report yet" sub="Generate one to preview it here and download it as Markdown." />
      )}
      {report && !loading && (
        <Card>
          <p className="font-mono text-[10px] text-gray-500 mb-3">Generated {report.generated_at}</p>
          <div className={PROSE}>
            <ReactMarkdown>{flattenDetails(report.markdown)}</ReactMarkdown>
          </div>
        </Card>
      )}
    </div>
  );
}
