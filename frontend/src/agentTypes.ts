export type TaskPackage = {
  id: string;
  title: string;
  family: "terminal" | "browser";
  category: string;
  instruction: string;
  hash: string;
  verifier_version: string;
};
export type AgentSummary = {
  id: string;
  title: string;
  status: string;
  provenance: string;
  imported: boolean;
  created_at: string;
};
export type AgentTrial = {
  id: string;
  task_id: string;
  config_id: string;
  repetition: number;
  attempt: number;
  status: string;
  data: {
    started_at: string | null;
    finished_at: string | null;
    elapsed_ms: number | null;
    previous_attempt_id: string | null;
    cancel_requested: boolean;
    error_category: string | null;
    verification: {
      passed: boolean;
      version: string;
      checks: Record<string, boolean>;
    } | null;
    trace: {
      step: number;
      action: Record<string, string>;
      observation: {
        text: string;
        exit_code: number;
        truncated: boolean;
        elapsed_ms?: number;
      };
    }[];
    artifacts: {
      name: string;
      sha256: string;
      size: number;
      available: boolean;
    }[];
    usage: {
      input_tokens: number;
      output_tokens: number;
      total_tokens: number;
    } | null;
    runtime: Record<string, unknown>;
    possibly_incurred_usage: boolean;
  };
};
export type AgentRun = AgentSummary & {
  snapshot_hash: string;
  trials: AgentTrial[];
  metrics: {
    scheduled_slots: number;
    attempts: number;
    valid_verifications: number;
    passed: number;
    failed: number;
    invalid_or_pending: number;
  };
  snapshot: {
    tasks: TaskPackage[];
    configurations: {
      id: string;
      name: string;
      model: string;
      model_digest: string | null;
      instructions: string;
      seed: number;
      temperature: number | null;
      max_output_tokens: number;
    }[];
    repetitions: number;
    limits: Record<string, number>;
    environment: Record<string, unknown>;
  };
};
