export type CatalogEntry = {
  id: string;
  kind: "dataset" | "rubric";
  hash: string;
  data: {
    name?: string;
    version: string;
    cases?: { id: string; title: string }[];
    [key: string]: unknown;
  };
};
export type ModelInventory = {
  available: boolean;
  message: string;
  models: { name: string; digest: string; local: boolean }[];
};
export type RunSummary = {
  id: string;
  title: string;
  status: string;
  provenance: string;
  created_at: string;
};
export type Trial = {
  id: string;
  case_id: string;
  config_id: string;
  repetition: number;
  attempt: number;
  status: string;
  data: {
    output: string | null;
    error_message?: string;
    error_category?: string;
    latency_ms?: number;
    usage: {
      input_tokens: number;
      output_tokens: number;
      total_tokens: number;
    } | null;
    cost_usd: number | null;
    possibly_incurred_usage: boolean;
    previous_attempt_id: string | null;
  };
};
export type ExperimentRun = RunSummary & {
  imported: boolean;
  source_id?: string;
  counts: Record<string, number>;
  trials: Trial[];
  reviewer_key: string;
  pair_count?: number;
  missing_pairs?: number;
  snapshot_hash: string;
  snapshot: {
    dataset: CatalogEntry;
    rubric: CatalogEntry;
    repetitions: number;
    cases: { id: string; title: string }[];
    configurations: {
      id: string;
      name: string;
      model: string;
      model_digest?: string;
      hash: string;
    }[];
    limits: {
      max_attempts: number;
      max_output_tokens: number;
      request_timeout_seconds: number;
      max_elapsed_seconds: number;
    };
    environment: {
      application_revision: string | null;
      python: string;
      platform: string;
      adapter_version: string;
    };
  };
};
