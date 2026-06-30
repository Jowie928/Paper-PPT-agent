import type { ReactNode } from "react";
import { useEffect, useState } from "react";
import { AlertTriangle, Bot, CheckCircle2, Database, Eye, FileText, GitBranch, Hammer, Loader2, Trash2, XCircle } from "lucide-react";
import { deleteAgentRunMemory, fetchAgentRunArtifact, fetchAgentRunMemory } from "../../lib/api";
import { Badge } from "../ui/badge";
import type { AgentRunArtifact, AgentRunArtifactContent, AgentRunMemoryItem, AgentRunReport } from "../../lib/types";

interface AgentRunReportPanelProps {
  report: AgentRunReport;
  jobId?: string | null;
}

export function AgentRunReportPanel({ report, jobId }: AgentRunReportPanelProps) {
  const failedChecks = report.eval.checks.filter((check) => check.passed === false);
  const diagnosisItems = report.diagnosis.length
    ? report.diagnosis
    : failedChecks.map((check) => check.message ?? check.name ?? "Eval check failed.");
  const completedRoles = report.timeline.filter((event) => event.event_type === "role" && event.status === "complete");
  const roleEvents = report.timeline.filter((event) => event.event_type === "role");
  const availableArtifacts = report.artifacts.filter((artifact) => artifact.exists);
  const [artifactPreview, setArtifactPreview] = useState<AgentRunArtifactContent | null>(null);
  const [artifactLoadingPath, setArtifactLoadingPath] = useState<string | null>(null);
  const [artifactError, setArtifactError] = useState<string | null>(null);
  const [memoryItems, setMemoryItems] = useState<AgentRunMemoryItem[]>([]);
  const [memoryLoading, setMemoryLoading] = useState(false);
  const [memoryError, setMemoryError] = useState<string | null>(null);
  const [deletingMemoryId, setDeletingMemoryId] = useState<string | null>(null);

  useEffect(() => {
    if (!jobId) {
      setMemoryItems([]);
      setMemoryError(null);
      setMemoryLoading(false);
      return;
    }
    let cancelled = false;
    setMemoryLoading(true);
    setMemoryError(null);
    fetchAgentRunMemory(jobId)
      .then((payload) => {
        if (!cancelled) {
          setMemoryItems(payload.items);
        }
      })
      .catch((error) => {
        if (!cancelled) {
          setMemoryItems([]);
          setMemoryError(error instanceof Error ? error.message : "Failed to load memory.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setMemoryLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [jobId]);

  const handleOpenArtifact = async (artifact: AgentRunArtifact) => {
    if (!jobId || !artifact.exists) {
      return;
    }
    setArtifactLoadingPath(artifact.path);
    setArtifactError(null);
    try {
      const content = await fetchAgentRunArtifact({ jobId, path: artifact.path });
      setArtifactPreview(content);
    } catch (error) {
      setArtifactPreview(null);
      setArtifactError(error instanceof Error ? error.message : "Failed to load artifact.");
    } finally {
      setArtifactLoadingPath(null);
    }
  };

  const handleDeleteMemory = async (memoryId: string) => {
    if (!jobId) {
      return;
    }
    setDeletingMemoryId(memoryId);
    setMemoryError(null);
    try {
      await deleteAgentRunMemory(jobId, memoryId);
      setMemoryItems((items) => items.filter((item) => item.id !== memoryId));
    } catch (error) {
      setMemoryError(error instanceof Error ? error.message : "Failed to delete memory.");
    } finally {
      setDeletingMemoryId(null);
    }
  };

  return (
    <section className="agent-run-report">
      <header className="agent-run-report-header">
        <div>
          <h2>Run Report</h2>
          <p>{report.workflow_id} / {report.run_id}</p>
        </div>
        <Badge variant={report.passed === false ? "destructive" : report.status === "complete" ? "success" : "default"}>
          {report.passed === false ? "failed" : report.status}
        </Badge>
      </header>

      <div className="agent-run-report-grid">
        <ReportCard icon={<GitBranch size={16} />} title="Planner">
          <p>{report.planner.reason || "No planner reason recorded."}</p>
          <dl>
            <dt>Confidence</dt>
            <dd>{report.planner.confidence == null ? "N/A" : report.planner.confidence.toFixed(2)}</dd>
            <dt>Candidates</dt>
            <dd>{report.planner.candidate_scores.length}</dd>
          </dl>
        </ReportCard>

        <ReportCard icon={<Bot size={16} />} title="Agents">
          <p>{completedRoles.length} completed role events</p>
          <ul>
            {roleEvents.slice(0, 6).map((event, index) => (
              <li key={`${event.task_id ?? "task"}-${event.status}-${index}`}>
                <span>{event.role ?? "role"}</span>
                <Badge variant={event.status === "error" ? "destructive" : event.status === "complete" ? "success" : "default"}>
                  {event.status}
                </Badge>
              </li>
            ))}
          </ul>
        </ReportCard>

        <ReportCard icon={<Hammer size={16} />} title="Tools">
          <p>{report.tools.length} tool calls</p>
          <ul>
            {report.tools.slice(0, 6).map((tool, index) => (
              <li key={`${tool.tool_name}-${tool.task_id ?? index}`}>
                <span>{tool.tool_name}</span>
                <Badge variant={tool.status === "error" ? "destructive" : "success"}>
                  {tool.permission_decision || tool.status}
                </Badge>
              </li>
            ))}
          </ul>
        </ReportCard>

        <ReportCard icon={<FileText size={16} />} title="Artifacts">
          <p>{availableArtifacts.length}/{report.artifacts.length} available</p>
          <ul>
            {report.artifacts.slice(0, 8).map((artifact) => (
              <li key={artifact.path}>
                <span>{artifact.kind}: {artifact.path}</span>
                <span className="agent-run-row-actions">
                  {artifact.exists && jobId && canPreviewArtifact(artifact) ? (
                    <button
                      type="button"
                      className="agent-run-icon-button"
                      onClick={() => void handleOpenArtifact(artifact)}
                      title="Open artifact"
                    >
                      {artifactLoadingPath === artifact.path ? <Loader2 size={13} className="spin" /> : <Eye size={13} />}
                    </button>
                  ) : artifact.exists ? (
                    <CheckCircle2 size={13} />
                  ) : (
                    <XCircle size={13} />
                  )}
                </span>
              </li>
            ))}
          </ul>
        </ReportCard>
      </div>

      {artifactError ? <p className="agent-run-inline-error">{artifactError}</p> : null}
      {artifactPreview ? (
        <section className="agent-run-report-section agent-run-artifact-preview">
          <h3><FileText size={15} />Artifact Preview</h3>
          <p className="agent-run-muted">{artifactPreview.kind}: {artifactPreview.path}</p>
          <pre>{artifactPreview.content}</pre>
        </section>
      ) : null}

      <section className="agent-run-report-section">
        <h3><Database size={15} />Memory</h3>
        {memoryLoading ? (
          <p className="agent-run-muted">Loading memory...</p>
        ) : memoryError ? (
          <p className="agent-run-inline-error">{memoryError}</p>
        ) : memoryItems.length > 0 ? (
          <div className="agent-run-memory-list">
            {memoryItems.slice(0, 8).map((item) => (
              <div className="agent-run-memory-item" key={item.id}>
                <div>
                  <strong>{item.kind} / {item.scope}</strong>
                  <p>{item.text}</p>
                  {item.source_ref ? <em>{item.source_ref}</em> : null}
                </div>
                {jobId ? (
                  <button
                    type="button"
                    className="agent-run-icon-button agent-run-danger-button"
                    onClick={() => void handleDeleteMemory(item.id)}
                    disabled={deletingMemoryId === item.id}
                    title="Delete memory"
                  >
                    {deletingMemoryId === item.id ? <Loader2 size={13} className="spin" /> : <Trash2 size={13} />}
                  </button>
                ) : null}
              </div>
            ))}
          </div>
        ) : (
          <p className="agent-run-muted">No active memory items.</p>
        )}
      </section>

      <section className="agent-run-report-section">
        <h3>Eval Checks</h3>
        {report.eval.available ? (
          <div className="agent-run-checks">
            {report.eval.checks.map((check, index) => (
              <div className="agent-run-check" key={`${check.name ?? "check"}-${index}`}>
                {check.passed === false ? <AlertTriangle size={15} /> : <CheckCircle2 size={15} />}
                <span>{check.name ?? "check"}</span>
                <em>{check.message ?? ""}</em>
              </div>
            ))}
          </div>
        ) : (
          <p className="agent-run-muted">Eval report is not available.</p>
        )}
      </section>

      <section className="agent-run-report-section">
        <h3>Diagnosis</h3>
        {diagnosisItems.length > 0 ? (
          <ul className="agent-run-diagnosis">
            {diagnosisItems.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}
          </ul>
        ) : (
          <p className="agent-run-muted">No blocking issues detected.</p>
        )}
      </section>
    </section>
  );
}

function ReportCard({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <section className="agent-run-card">
      <h3>{icon}{title}</h3>
      {children}
    </section>
  );
}

function canPreviewArtifact(artifact: AgentRunArtifact): boolean {
  return [".md", ".txt", ".json", ".jsonl"].some((suffix) => artifact.path.toLowerCase().endsWith(suffix));
}
