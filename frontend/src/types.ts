export type Role = "owner" | "reviewer";
export type Side = "A" | "B";
export const dimensions = [
  "correctness",
  "instruction_following",
  "clarity",
  "helpfulness",
  "tone",
] as const;
export type Dimension = (typeof dimensions)[number];
export type Outcome = "A" | "B" | "tie" | "insufficient_evidence";
export type Evidence = {
  side: Side;
  kind: "passage" | "omission";
  note: string;
  quote?: string | null;
  start?: number | null;
  end?: number | null;
};
export type ReviewForm = {
  outcome: Outcome | "";
  ratings: Record<Side, Record<Dimension, number | null | "">>;
  evidence: Evidence[];
  rationale: string;
  request_id: string;
};
export type Rubric = {
  version: string;
  dimensions: Record<
    Dimension,
    { label: string; description: string; anchors: Record<string, string> }
  >;
};
export type QueueItem = {
  id: string;
  ordinal: number;
  title: string;
  category: string;
  status: "pending" | "submitted" | "abandoned";
};
export type Assignment = QueueItem & {
  prompt: string;
  context: string;
  responses: Record<Side, string>;
  rubric: Rubric;
  experiment_status: string;
  draft: Partial<ReviewForm> | null;
  review: ReviewForm | null;
  submitted_at: string | null;
  revision: number;
  read_only: boolean;
  unblinded: boolean;
  revision_history: {
    review: ReviewForm;
    submitted_at: string;
    correction_reason: string;
    unblinded?: boolean;
  }[];
  provenance: string;
};
export type Workspace = {
  missing_pairs: number;
  imported: boolean;
  id: string;
  title: string;
  status: string;
  total: number;
  submitted: number;
  pending: number;
  abandoned: number;
  configuration_count: number;
  reviewer_key: string;
  dataset_version: string;
  rubric_version: string;
  provenance: string;
  created_at: string;
};
export type ReportData = {
  experiment_id: string;
  provenance: string;
  imported: boolean;
  scheduled_pairs: number;
  missing_pairs: number;
  title: string;
  submitted: number;
  abandoned: number;
  total: number;
  decisive_reviews: number;
  outcomes: Record<Outcome, number>;
  configurations: {
    id: string;
    name: string;
    source: string;
    wins: number;
    win_share: number | null;
    ratings: Record<Dimension, { mean: number | null; count: number }>;
  }[];
  dataset_version: string;
  rubric_version: string;
  dataset_hash: string;
  rubric_hash: string;
  finalized_at: string;
  grading: {
    version: string;
    graded: number;
    ungraded: number;
    overlap: number;
    agreements: number;
    disagreements: number;
    items: {
      id: string;
      title: string;
      category: string;
      repetition: number;
      human: Outcome | null;
      automated: Outcome | null;
      checks: Record<Side, boolean> | null;
      expected: string | null;
      agreement: boolean | null;
      outputs: Record<Side, string> | null;
      evidence: ReviewForm["evidence"];
      rationale: string | null;
    }[];
  };
};
