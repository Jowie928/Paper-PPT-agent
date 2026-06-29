import type { ReactNode } from "react";
import { AlertTriangle, Bot, CheckCircle2, FileText, GitBranch, Hammer, XCircle } from "lucide-react";
import { Badge } from "../ui/badge";
import type { AgentRunReport } from "../../lib/types";


interface AgentRunReportPanelProps {
  report: AgentRunReport;
}

export function AgentRunReportPanel({ report }: AgentRunReportPanelProps) {
  const failedChecks = report.eval.checks.filter((check) => check.passed === false);
  const completedRoles = report.timeline.filter((event) => event.event_type === "role" && event.status === "complete");
  const roleEvents = report.timeline.filter((event) => event.event_type === "role");
  const availableArtifacts = report.artifacts.filter((artifact) => artifact.exists);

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
                {artifact.exists ? <CheckCircle2 size={13} /> : <XCircle size={13} />}
              </li>
            ))}
          </ul>
        </ReportCard>
      </div>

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
        {report.diagnosis.length > 0 || failedChecks.length > 0 ? (
          <ul className="agent-run-diagnosis">
            {report.diagnosis.map((item) => <li key={item}>{item}</li>)}
            {failedChecks.map((check, index) => (
              <li key={`${check.name ?? "failed"}-${index}`}>{check.message ?? check.name}</li>
            ))}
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
