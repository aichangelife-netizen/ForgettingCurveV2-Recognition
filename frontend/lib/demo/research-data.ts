export type ResearchParticipantRecord = {
  id: number;
  display_name: string;
  participant_code: string;
  created_at: string;
};

export type ResearchExperimentRecord = {
  id: string;
  participant_id: number;
  language_pair: string;
  status: "active" | "completed" | "cancelled";
  task_count: number;
  items_per_task: number;
  completed_task_count: number;
  valid_observation_count: number;
  created_at: string;
  completed_at: string | null;
  latest_curve_id: string | null;
};

export type ResearchTaskRecord = {
  id: string;
  experiment_id: string;
  task_order: number;
  interval_seconds: number;
  status: "completed" | "due" | "waiting" | "learning" | "locked";
  item_count: number;
  correct_count: number | null;
  scheduled_at: string;
  completed_at: string | null;
  representative_actual_retention_seconds: number | null;
};

export type ObservedPointRecord = {
  retention_seconds: number;
  correct_count: number;
  total_count: number;
  observed_retention_rate: number;
  predicted_retention_rate: number;
};

export type CurveModelRecord = {
  id: string;
  participant_id: number;
  language_pair: string;
  trigger_experiment_id: string;
  version: number;
  model_name: string;
  initial_retention_b: number;
  initial_retention_is_fixed: boolean;
  time_scale_T_seconds: number;
  shape_c: number;
  valid_observation_count: number;
  completed_time_point_count: number;
  log_likelihood: number;
  converged: boolean;
  fitted_at: string;
  observed_points: ObservedPointRecord[];
};

export const researchParticipants: ResearchParticipantRecord[] = [
  {
    id: 101,
    display_name: "Mina Park",
    participant_code: "P-AB12CD34",
    created_at: "2026-07-18T09:15:00Z",
  },
  {
    id: 208,
    display_name: "Jonas Meyer",
    participant_code: "P-DE77LM90",
    created_at: "2026-07-21T10:20:00Z",
  },
  {
    id: 315,
    display_name: "Sofia Rivera",
    participant_code: "P-ES45QZ18",
    created_at: "2026-07-22T14:05:00Z",
  },
  {
    id: 427,
    display_name: "Lian Chen",
    participant_code: "P-ZH66AA21",
    created_at: "2026-07-26T08:45:00Z",
  },
];

export const researchExperiments: ResearchExperimentRecord[] = [
  {
    id: "EXP-KO-001",
    participant_id: 101,
    language_pair: "Korean to English",
    status: "completed",
    task_count: 5,
    items_per_task: 20,
    completed_task_count: 5,
    valid_observation_count: 96,
    created_at: "2026-07-18T09:35:00Z",
    completed_at: "2026-07-28T11:10:00Z",
    latest_curve_id: "curve_101_ko_v2",
  },
  {
    id: "EXP-DE-002",
    participant_id: 101,
    language_pair: "German to English",
    status: "active",
    task_count: 5,
    items_per_task: 20,
    completed_task_count: 2,
    valid_observation_count: 39,
    created_at: "2026-07-29T15:00:00Z",
    completed_at: null,
    latest_curve_id: null,
  },
  {
    id: "EXP-DE-003",
    participant_id: 208,
    language_pair: "German to English",
    status: "active",
    task_count: 5,
    items_per_task: 20,
    completed_task_count: 1,
    valid_observation_count: 18,
    created_at: "2026-07-21T11:00:00Z",
    completed_at: null,
    latest_curve_id: null,
  },
  {
    id: "EXP-ES-004",
    participant_id: 315,
    language_pair: "Spanish to English",
    status: "completed",
    task_count: 5,
    items_per_task: 20,
    completed_task_count: 5,
    valid_observation_count: 91,
    created_at: "2026-07-22T16:15:00Z",
    completed_at: "2026-08-01T09:30:00Z",
    latest_curve_id: "curve_315_es_v4",
  },
  {
    id: "EXP-ZH-005",
    participant_id: 427,
    language_pair: "Simplified Chinese to English",
    status: "active",
    task_count: 5,
    items_per_task: 20,
    completed_task_count: 3,
    valid_observation_count: 55,
    created_at: "2026-07-26T09:20:00Z",
    completed_at: null,
    latest_curve_id: "curve_427_zh_v1",
  },
];

export const researchTasks: ResearchTaskRecord[] = [
  {
    id: "task_ko_1",
    experiment_id: "EXP-KO-001",
    task_order: 1,
    interval_seconds: 600,
    status: "completed",
    item_count: 20,
    correct_count: 19,
    scheduled_at: "2026-07-18T10:10:00Z",
    completed_at: "2026-07-18T10:12:00Z",
    representative_actual_retention_seconds: 720,
  },
  {
    id: "task_ko_2",
    experiment_id: "EXP-KO-001",
    task_order: 2,
    interval_seconds: 3600,
    status: "completed",
    item_count: 20,
    correct_count: 17,
    scheduled_at: "2026-07-18T11:35:00Z",
    completed_at: "2026-07-18T11:38:00Z",
    representative_actual_retention_seconds: 3780,
  },
  {
    id: "task_ko_3",
    experiment_id: "EXP-KO-001",
    task_order: 3,
    interval_seconds: 86400,
    status: "completed",
    item_count: 20,
    correct_count: 15,
    scheduled_at: "2026-07-19T09:35:00Z",
    completed_at: "2026-07-19T09:45:00Z",
    representative_actual_retention_seconds: 87000,
  },
  {
    id: "task_ko_4",
    experiment_id: "EXP-KO-001",
    task_order: 4,
    interval_seconds: 259200,
    status: "completed",
    item_count: 20,
    correct_count: 12,
    scheduled_at: "2026-07-21T09:35:00Z",
    completed_at: "2026-07-21T09:55:00Z",
    representative_actual_retention_seconds: 260400,
  },
  {
    id: "task_ko_5",
    experiment_id: "EXP-KO-001",
    task_order: 5,
    interval_seconds: 604800,
    status: "completed",
    item_count: 20,
    correct_count: 9,
    scheduled_at: "2026-07-25T09:35:00Z",
    completed_at: "2026-07-25T10:00:00Z",
    representative_actual_retention_seconds: 606300,
  },
  {
    id: "task_de_1",
    experiment_id: "EXP-DE-002",
    task_order: 1,
    interval_seconds: 600,
    status: "completed",
    item_count: 20,
    correct_count: 16,
    scheduled_at: "2026-07-29T15:45:00Z",
    completed_at: "2026-07-29T15:47:00Z",
    representative_actual_retention_seconds: 720,
  },
  {
    id: "task_de_2",
    experiment_id: "EXP-DE-002",
    task_order: 2,
    interval_seconds: 3600,
    status: "completed",
    item_count: 20,
    correct_count: 14,
    scheduled_at: "2026-07-29T16:45:00Z",
    completed_at: "2026-07-29T16:55:00Z",
    representative_actual_retention_seconds: 4200,
  },
  {
    id: "task_de_3",
    experiment_id: "EXP-DE-002",
    task_order: 3,
    interval_seconds: 86400,
    status: "waiting",
    item_count: 20,
    correct_count: null,
    scheduled_at: "2026-07-30T15:45:00Z",
    completed_at: null,
    representative_actual_retention_seconds: null,
  },
  {
    id: "task_de_4",
    experiment_id: "EXP-DE-002",
    task_order: 4,
    interval_seconds: 259200,
    status: "locked",
    item_count: 20,
    correct_count: null,
    scheduled_at: "2026-08-01T15:45:00Z",
    completed_at: null,
    representative_actual_retention_seconds: null,
  },
  {
    id: "task_de_5",
    experiment_id: "EXP-DE-002",
    task_order: 5,
    interval_seconds: 604800,
    status: "locked",
    item_count: 20,
    correct_count: null,
    scheduled_at: "2026-08-05T15:45:00Z",
    completed_at: null,
    representative_actual_retention_seconds: null,
  },
];

export const curveModels: CurveModelRecord[] = [
  {
    id: "curve_101_ko_v1",
    participant_id: 101,
    language_pair: "Korean to English",
    trigger_experiment_id: "EXP-KO-001",
    version: 1,
    model_name: "Normalized power-exponential forgetting curve",
    initial_retention_b: 1,
    initial_retention_is_fixed: true,
    time_scale_T_seconds: 172800,
    shape_c: 0.62,
    valid_observation_count: 82,
    completed_time_point_count: 5,
    log_likelihood: -48.72,
    converged: true,
    fitted_at: "2026-07-27T12:30:00Z",
    observed_points: [
      point(600, 19, 20, 0.95),
      point(3600, 17, 20, 0.86),
      point(86400, 15, 20, 0.75),
      point(259200, 12, 20, 0.58),
      point(604800, 9, 20, 0.39),
    ],
  },
  {
    id: "curve_101_ko_v2",
    participant_id: 101,
    language_pair: "Korean to English",
    trigger_experiment_id: "EXP-KO-001",
    version: 2,
    model_name: "Normalized power-exponential forgetting curve",
    initial_retention_b: 1,
    initial_retention_is_fixed: true,
    time_scale_T_seconds: 194400,
    shape_c: 0.68,
    valid_observation_count: 96,
    completed_time_point_count: 5,
    log_likelihood: -44.18,
    converged: true,
    fitted_at: "2026-07-28T12:20:00Z",
    observed_points: [
      point(600, 19, 20, 0.96),
      point(3600, 17, 20, 0.88),
      point(86400, 15, 20, 0.73),
      point(259200, 12, 20, 0.56),
      point(604800, 9, 20, 0.41),
    ],
  },
  {
    id: "curve_315_es_v4",
    participant_id: 315,
    language_pair: "Spanish to English",
    trigger_experiment_id: "EXP-ES-004",
    version: 4,
    model_name: "Normalized power-exponential forgetting curve",
    initial_retention_b: 1,
    initial_retention_is_fixed: true,
    time_scale_T_seconds: 230400,
    shape_c: 0.71,
    valid_observation_count: 91,
    completed_time_point_count: 5,
    log_likelihood: -41.03,
    converged: true,
    fitted_at: "2026-08-01T12:00:00Z",
    observed_points: [
      point(600, 18, 20, 0.95),
      point(3600, 17, 20, 0.89),
      point(86400, 16, 20, 0.76),
      point(259200, 13, 20, 0.6),
      point(604800, 10, 20, 0.43),
    ],
  },
  {
    id: "curve_427_zh_v1",
    participant_id: 427,
    language_pair: "Simplified Chinese to English",
    trigger_experiment_id: "EXP-ZH-005",
    version: 1,
    model_name: "Normalized power-exponential forgetting curve",
    initial_retention_b: 1,
    initial_retention_is_fixed: true,
    time_scale_T_seconds: 151200,
    shape_c: 0.66,
    valid_observation_count: 55,
    completed_time_point_count: 5,
    log_likelihood: -52.46,
    converged: true,
    fitted_at: "2026-08-01T08:10:00Z",
    observed_points: [
      point(600, 18, 20, 0.94),
      point(3600, 15, 20, 0.83),
      point(86400, 12, 20, 0.7),
      point(259200, 10, 20, 0.52),
      point(604800, 7, 20, 0.33),
    ],
  },
];

function point(
  retention_seconds: number,
  correct_count: number,
  total_count: number,
  predicted_retention_rate: number,
): ObservedPointRecord {
  return {
    retention_seconds,
    correct_count,
    total_count,
    observed_retention_rate: correct_count / total_count,
    predicted_retention_rate,
  };
}

export function getParticipantById(id: number) {
  return researchParticipants.find((participant) => participant.id === id);
}

export function getExperimentById(id: string) {
  return researchExperiments.find((experiment) => experiment.id === id);
}

export function getExperimentsForParticipant(participantId: number) {
  return researchExperiments.filter(
    (experiment) => experiment.participant_id === participantId,
  );
}

export function getTasksForExperiment(experimentId: string) {
  return researchTasks
    .filter((task) => task.experiment_id === experimentId)
    .sort((a, b) => a.task_order - b.task_order);
}

export function getCurveById(id: string | null) {
  if (!id) {
    return undefined;
  }

  return curveModels.find((curve) => curve.id === id);
}

export function getCurvesForParticipantLanguagePair(
  participantId: number,
  languagePair: string,
) {
  return curveModels
    .filter(
      (curve) =>
        curve.participant_id === participantId &&
        curve.language_pair === languagePair,
    )
    .sort((a, b) => b.version - a.version);
}

export function getResearchParticipantSummary(participantId: number) {
  const participantExperiments = getExperimentsForParticipant(participantId);
  const languagePairs = Array.from(
    new Set(participantExperiments.map((experiment) => experiment.language_pair)),
  );
  const participantCurves = curveModels.filter(
    (curve) => curve.participant_id === participantId,
  );
  const latestExperiment = [...participantExperiments].sort((a, b) =>
    (b.completed_at ?? b.created_at).localeCompare(a.completed_at ?? a.created_at),
  )[0];

  return {
    languagePairs,
    experimentCount: participantExperiments.length,
    completedExperimentCount: participantExperiments.filter(
      (experiment) => experiment.status === "completed",
    ).length,
    officialCurveCount: participantCurves.length,
    latestStatus: latestExperiment?.status ?? "No experiments",
    latestCurve:
      getCurveById(latestExperiment?.latest_curve_id ?? null)?.language_pair ??
      "No official curve",
  };
}
