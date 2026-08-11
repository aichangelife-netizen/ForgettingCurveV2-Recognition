import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import React, { act } from "react";
import { AppHeader } from "@/components/ui/AppHeader";
import {
  NextDelayedTestCountdown,
  formatCountdown,
  selectNextDelayedTest,
} from "@/components/ui/NextDelayedTestCountdown";
import Home from "@/app/page";
import CreateParticipantPage from "@/app/participant/create/page";
import ResumeParticipantPage from "@/app/participant/resume/page";
import SwitchParticipantPage from "@/app/participant/switch/page";
import DashboardPage from "@/app/dashboard/page";
import CurveDetailPage from "@/app/curves/[curveId]/page";
import CurvesListPage from "@/app/curves/page";
import DemoDashboardPage from "@/app/demo/dashboard/page";
import NewExperimentPage from "@/app/experiments/new/page";
import ParticipantExperimentDetailPage from "@/app/experiments/[experimentId]/page";
import ActivationReviewPage from "@/app/tasks/[taskId]/activation/page";
import RealDelayedTestPage from "@/app/tasks/[taskId]/test/page";
import RealTaskStudyPage from "@/app/tasks/[taskId]/study/page";
import WaitingTaskPage from "@/app/tasks/[taskId]/waiting/page";
import ResearchLandingPage from "@/app/research/page";
import ResearchLanguagesPage from "@/app/research/languages/page";
import ResearchLanguagePairsPage from "@/app/research/language-pairs/page";
import ResearchVocabularyPage from "@/app/research/vocabulary/page";
import VocabularyImportPage from "@/app/research/vocabulary/import/page";
import ResearchParticipantsPage from "@/app/research/participants/page";
import ParticipantDetailPage from "@/app/research/participants/[participantId]/page";
import ExperimentDetailPage from "@/app/research/experiments/[experimentId]/page";
import StudyPage from "@/app/tasks/demo/study/page";
import DelayedTestPage from "@/app/tasks/demo/test/page";

const navigationMocks = vi.hoisted(() => ({
  push: vi.fn(),
  replace: vi.fn(),
  router: null as null | { push: ReturnType<typeof vi.fn>; replace: ReturnType<typeof vi.fn> },
  pathname: "/",
  params: { experimentId: "501", taskId: "701" },
  curveParams: { curveId: "801" },
}));
navigationMocks.router = {
  push: navigationMocks.push,
  replace: navigationMocks.replace,
};

vi.mock("next/navigation", () => ({
  usePathname: () => navigationMocks.pathname,
  useParams: () =>
    navigationMocks.pathname.startsWith("/curves/")
      ? navigationMocks.curveParams
      : navigationMocks.params,
  useRouter: () => navigationMocks.router,
}));

describe("Stage 2 prototype", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
    vi.unstubAllGlobals();
    navigationMocks.push.mockReset();
    navigationMocks.replace.mockReset();
    navigationMocks.pathname = "/";
    navigationMocks.params = { experimentId: "501", taskId: "701" };
    navigationMocks.curveParams = { curveId: "801" };
    window.localStorage.clear();
  });

  function mockHealthyBackend() {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          status: "ok",
          service: "forgetting-curve-v2",
        }),
      }),
    );
  }

  it("shows the correct no-session home actions", async () => {
    mockHealthyBackend();

    render(<Home />);

    expect(
      screen.getByRole("link", { name: "Create New Participant" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Resume by Participant Code" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Research" }),
    ).toBeInTheDocument();
    await screen.findByText("forgetting-curve-v2");
  });

  it("does not display Resume Current Experiment on the no-session home", async () => {
    mockHealthyBackend();

    render(<Home />);

    expect(
      screen.queryByText("Resume Current Experiment"),
    ).not.toBeInTheDocument();
    await screen.findByText("forgetting-curve-v2");
  });

  it("does not display Create Design on the no-session home", async () => {
    mockHealthyBackend();

    render(<Home />);

    expect(screen.queryByText("Create Design")).not.toBeInTheDocument();
    await screen.findByText("forgetting-curve-v2");
  });

  it("home with a session shows current participant actions", async () => {
    writeStoredSession({ displayName: "Hao", participantCode: "P-ABCD2345" });
    mockHealthyBackend();

    render(<Home />);

    expect(await screen.findByText("Hao")).toBeInTheDocument();
    expect(screen.getByText("Participant Code P-ABCD2345")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open Dashboard" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "New Experiment" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Switch Participant" })).toBeInTheDocument();
  });

  it("create page validates Display Name", () => {
    render(<CreateParticipantPage />);

    fireEvent.click(screen.getByRole("button", { name: "Create Participant" }));

    expect(screen.getByText("Display Name is required.")).toBeInTheDocument();
  });

  it("create page calls the real create API and writes the session", async () => {
    const fetchSpy = mockFetch({
      "/api/participants": apiParticipant(1, "Hao", "P-ABCD2345"),
    });
    render(<CreateParticipantPage />);

    fireEvent.change(screen.getByLabelText("Display Name"), {
      target: { value: "  Hao  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create Participant" }));

    expect(await screen.findByText("P-ABCD2345")).toBeInTheDocument();
    expect(fetchSpy).toHaveBeenCalledWith(
      expect.stringContaining("/api/participants"),
      expect.objectContaining({
        body: JSON.stringify({ display_name: "Hao" }),
        method: "POST",
      }),
    );
    expect(readStoredSession()).toEqual({
      version: 1,
      participantId: 1,
      participantCode: "P-ABCD2345",
      displayName: "Hao",
    });
  });

  it("duplicate participant creation submission is prevented while loading", async () => {
    const fetchSpy = vi.fn(() => new Promise<Response>(() => {}));
    vi.stubGlobal("fetch", fetchSpy);
    render(<CreateParticipantPage />);

    fireEvent.change(screen.getByLabelText("Display Name"), {
      target: { value: "Hao" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create Participant" }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Creating..." })).toBeDisabled();
    });
    fireEvent.click(screen.getByRole("button", { name: "Creating..." }));

    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });

  it("copy Participant Code provides feedback", async () => {
    mockFetch({ "/api/participants": apiParticipant(1, "Hao", "P-ABCD2345") });
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });
    render(<CreateParticipantPage />);

    fireEvent.change(screen.getByLabelText("Display Name"), {
      target: { value: "Hao" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create Participant" }));
    await screen.findByText("P-ABCD2345");
    fireEvent.click(screen.getByRole("button", { name: "Copy Participant Code" }));

    await waitFor(() => {
      expect(writeText).toHaveBeenCalledWith("P-ABCD2345");
    });
    expect(await screen.findByText("Participant Code copied.")).toBeInTheDocument();
  });

  it("resume normalizes lowercase and whitespace before calling the real API", async () => {
    const fetchSpy = mockFetch({
      "/api/participant-sessions/resume": apiParticipant(2, "Hao", "P-ABCD2345"),
    });
    render(<ResumeParticipantPage />);

    const codeInput = screen.getByLabelText("Participant Code");
    fireEvent.change(codeInput, { target: { value: "  p-abcd2345  " } });
    fireEvent.click(screen.getByRole("button", { name: "Resume Participant" }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("/api/participant-sessions/resume"),
        expect.objectContaining({
          body: JSON.stringify({ participant_code: "P-ABCD2345" }),
          method: "POST",
        }),
      );
    });
    expect(codeInput).toHaveValue("P-ABCD2345");
  });

  it("successful resume writes the session and navigates to dashboard", async () => {
    mockFetch({
      "/api/participant-sessions/resume": apiParticipant(2, "Hao", "P-ABCD2345"),
    });
    render(<ResumeParticipantPage />);

    fireEvent.change(screen.getByLabelText("Participant Code"), {
      target: { value: "P-ABCD2345" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Resume Participant" }));

    await waitFor(() => {
      expect(navigationMocks.push).toHaveBeenCalledWith("/dashboard");
    });
    expect(readStoredSession()?.participantId).toBe(2);
  });

  it("unknown code displays a not-found message", async () => {
    mockFetch({
      "/api/participant-sessions/resume": {
        ok: false,
        status: 404,
        body: {
          error: {
            code: "participant_not_found",
            message: "No participant was found for that Participant Code.",
          },
        },
      },
    });
    render(<ResumeParticipantPage />);

    fireEvent.change(screen.getByLabelText("Participant Code"), {
      target: { value: "P-ABCD2345" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Resume Participant" }));

    expect(
      await screen.findByText("No participant was found for that Participant Code."),
    ).toBeInTheDocument();
  });

  it("malformed code does not call the API", () => {
    const fetchSpy = mockFetch({});
    render(<ResumeParticipantPage />);

    fireEvent.change(screen.getByLabelText("Participant Code"), {
      target: { value: "P-AB12CD34" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Resume Participant" }));

    expect(screen.getByText("Use the format P-ABCD2345.")).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("loads experiment language pairs through the real public API client", async () => {
    writeStoredSession();
    mockFetch({
      "/api/language-pairs?active=true": [apiPair(1, "Japanese → English", 160)],
    });

    render(<NewExperimentPage />);

    expect(screen.getByRole("status")).toHaveTextContent("Loading language pairs");

    await waitFor(() => {
      expect(screen.getByRole("option", { name: "Japanese → English — 160 active words" })).toBeInTheDocument();
    });
    expect(screen.getByRole("table", { name: "Active language-pair vocabulary availability" })).toHaveTextContent("160 active words");
  });

  it("updates required vocabulary when task count or items per task changes", async () => {
    writeStoredSession();
    mockFetch({
      "/api/language-pairs?active=true": [apiPair(1, "Japanese → English", 160)],
    });
    render(<NewExperimentPage />);

    await screen.findByRole("option", { name: "Japanese → English — 160 active words" });
    expect(screen.getByText("Required vocabulary: 5")).toBeInTheDocument();
    expect(screen.getByText("Available vocabulary: 160")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Items per task"), {
      target: { value: "12" },
    });

    expect(screen.getByText("Required vocabulary: 60")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Items per task"), {
      target: { value: "1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Add Interval" }));
    expect(screen.getByText("Required vocabulary: 6")).toBeInTheDocument();
  });

  it("disables experiment creation for insufficient vocabulary", async () => {
    writeStoredSession();
    mockFetch({
      "/api/language-pairs?active=true": [
        apiPair(1, "Japanese → English", 160),
        apiPair(2, "Spanish → English", 4),
      ],
    });
    render(<NewExperimentPage />);

    await screen.findByRole("option", { name: "Spanish → English — 4 active words" });
    fireEvent.change(screen.getByLabelText("Language pair"), {
      target: { value: "2" },
    });

    expect(screen.getByText("Available vocabulary: 4")).toBeInTheDocument();
    expect(
      screen.getAllByText(
        "This design requires 5 active vocabulary items, but Spanish → English currently has 4.",
      ).length,
    ).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: "Create Experiment" })).toBeDisabled();
    expect(screen.getByText("Insufficient vocabulary")).toBeInTheDocument();
  });

  it("allows a 5 by 20 experiment when a pair has 100 active words", async () => {
    writeStoredSession();
    mockFetch({
      "/api/language-pairs?active=true": [apiPair(1, "French to English", 100)],
    });
    render(<NewExperimentPage />);

    await screen.findByRole("option", { name: "French → English — 100 active words" });
    fireEvent.change(screen.getByLabelText("Items per task"), {
      target: { value: "20" },
    });

    expect(screen.getByText("Required vocabulary: 100")).toBeInTheDocument();
    expect(screen.getByText("Available vocabulary: 100")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create Experiment" })).toBeEnabled();
  });

  it("creates a real experiment draft and navigates to its detail page", async () => {
    writeStoredSession({ participantId: 1 });
    const fetchSpy = mockFetch({
      "/api/language-pairs?active=true": [apiPair(1, "Japanese → English", 160)],
      "/api/participants/1/experiments": apiExperiment({
        id: 501,
        participant_id: 1,
        status: "draft",
      }),
    });
    render(<NewExperimentPage />);

    await screen.findByRole("option", { name: "Japanese → English — 160 active words" });
    fireEvent.click(screen.getByRole("button", { name: "Create Experiment" }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("/api/participants/1/experiments"),
        expect.objectContaining({
          body: JSON.stringify({
            language_pair_id: 1,
            items_per_task: 1,
            intervals_seconds: [600, 3600, 86400, 259200, 604800],
          }),
          method: "POST",
        }),
      );
      expect(navigationMocks.push).toHaveBeenCalledWith("/experiments/501");
    });
  });

  it("detects duplicate retention intervals after unit conversion", async () => {
    writeStoredSession();
    mockFetch({
      "/api/language-pairs?active=true": [apiPair(1, "Japanese → English", 160)],
    });
    render(<NewExperimentPage />);

    await screen.findByRole("option", { name: "Japanese → English — 160 active words" });
    fireEvent.change(screen.getByLabelText("Task 2"), { target: { value: "10" } });
    fireEvent.change(screen.getAllByLabelText("Unit")[1], {
      target: { value: "minutes" },
    });

    expect(
      screen.getByText("Retention intervals must not repeat after unit conversion."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create Experiment" })).toBeDisabled();
  });

  it("new experiment does not fall back to a hardcoded pair list", async () => {
    writeStoredSession();
    mockFetch({
      "/api/language-pairs?active=true": [apiPair(9, "Japanese → English", 160)],
    });

    render(<NewExperimentPage />);

    await screen.findByRole("option", { name: "Japanese → English — 160 active words" });
    expect(screen.queryByRole("option", { name: "Korean → English — 160 active words" })).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Stage9 Japanese → English — 5 active words" })).not.toBeInTheDocument();
  });

  it("participant experiment detail rejects session mismatches without details", async () => {
    writeStoredSession({ participantId: 1 });
    mockFetch({
      "/api/experiments/501": apiExperiment({
        id: 501,
        participant_id: 2,
        status: "draft",
      }),
    });

    render(<ParticipantExperimentDetailPage />);

    expect(await screen.findByText("Experiment unavailable")).toBeInTheDocument();
    expect(screen.queryByText("Japanese → English")).not.toBeInTheDocument();
  });

  it("participant experiment detail activates a draft and keeps vocabulary hidden", async () => {
    writeStoredSession({ participantId: 1 });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const fetchSpy = mockFetch({
      "/api/experiments/501/activate": apiExperiment({
        id: 501,
        participant_id: 1,
        status: "active",
        assignment_frozen_at: "2026-08-02T01:00:00Z",
        tasks: [
          apiExperimentTask(1, "ready", 2),
          apiExperimentTask(2, "ready", 2),
        ],
      }),
      "/api/experiments/501": apiExperiment({
        id: 501,
        participant_id: 1,
        status: "draft",
      }),
    });

    render(<ParticipantExperimentDetailPage />);

    expect(await screen.findByRole("heading", { name: "Experiment 501" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Activate" }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("/api/experiments/501/activate"),
        expect.objectContaining({ method: "POST" }),
      );
    });
    expect(await screen.findByText("Experiment activated. Vocabulary assignment is now frozen.")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getAllByText("Ready")).toHaveLength(2);
    });
    expect(screen.getAllByRole("link", { name: "Start Learning" })).toHaveLength(2);
    expect(screen.queryByText("source-1")).not.toBeInTheDocument();
    expect(screen.queryByText("vocabulary_item_id")).not.toBeInTheDocument();
  });

  it("experiment detail links ready and learning tasks to real study routes", async () => {
    writeStoredSession({ participantId: 1 });
    mockFetch({
      "/api/experiments/501": apiExperiment({
        id: 501,
        participant_id: 1,
        status: "active",
        tasks: [
          apiExperimentTask(1, "learning", 2),
          apiExperimentTask(2, "ready", 2),
          apiExperimentTask(3, "ready", 2),
        ],
      }),
    });

    render(<ParticipantExperimentDetailPage />);

    expect(await screen.findByRole("link", { name: "Continue Learning" })).toHaveAttribute("href", "/tasks/701/study");
    const startLinks = screen.getAllByRole("link", { name: "Start Learning" });
    expect(startLinks).toHaveLength(2);
    expect(startLinks[0]).toHaveAttribute("href", "/tasks/702/study");
    expect(startLinks[1]).toHaveAttribute("href", "/tasks/703/study");
  });

  it("study route requires a participant session", async () => {
    mockFetch({});

    render(<RealTaskStudyPage />);

    await waitFor(() => {
      expect(navigationMocks.replace).toHaveBeenCalledWith("/");
    });
  });

  it("opening a ready study route does not automatically start the task", async () => {
    writeStoredSession({ participantId: 1 });
    const fetchSpy = mockFetch({
      "/api/participants/1/experiments": [
        apiExperiment({ id: 501, participant_id: 1, status: "active" }),
      ],
    });

    render(<RealTaskStudyPage />);

    expect(await screen.findByRole("button", { name: "Start Task" })).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalledWith(
      expect.stringContaining("/api/participants/1/tasks/701/start"),
      expect.anything(),
    );
  });

  it("start learning loads study materials one card at a time", async () => {
    writeStoredSession({ participantId: 1 });
    const fetchSpy = mockFetch({
      "/api/participants/1/experiments": [
        apiExperiment({ id: 501, participant_id: 1, status: "active" }),
      ],
      "/api/participants/1/tasks/701/start": apiLearningSummary("learning"),
      "/api/participants/1/tasks/701/learning/materials": apiLearningMaterials(),
    });

    render(<RealTaskStudyPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Start Task" }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("/api/participants/1/tasks/701/start"),
        expect.objectContaining({ method: "POST" }),
      );
    });
    expect(await screen.findByText("house")).toBeInTheDocument();
    expect(screen.queryByText("casa")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Show Answer" }));
    expect(screen.getByText("casa")).toBeInTheDocument();
  });

  it("study card next and previous navigation works", async () => {
    writeStoredSession({ participantId: 1 });
    mockFetch({
      "/api/participants/1/experiments": [
        apiExperiment({ id: 501, participant_id: 1, status: "active" }),
      ],
      "/api/participants/1/tasks/701/start": apiLearningSummary("learning"),
      "/api/participants/1/tasks/701/learning/materials": apiLearningMaterials(),
    });

    render(<RealTaskStudyPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Start Task" }));
    await screen.findByText("house");
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText("water")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Previous" }));
    expect(screen.getByText("house")).toBeInTheDocument();
  });

  it("begin mastery check calls the API and hides canonical answer before submit", async () => {
    writeStoredSession({ participantId: 1 });
    const fetchSpy = mockFetch({
      "/api/participants/1/experiments": [
        apiExperiment({ id: 501, participant_id: 1, status: "active" }),
      ],
      "/api/participants/1/tasks/701/start": apiLearningSummary("learning"),
      "/api/participants/1/tasks/701/learning/materials": apiLearningMaterials(),
      "/api/participants/1/tasks/701/learning/begin-check": apiLearningSummary("learning"),
      "/api/participants/1/tasks/701/learning/next": apiNextItem(),
    });

    render(<RealTaskStudyPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Start Task" }));
    await screen.findByText("house");
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    fireEvent.click(screen.getByRole("button", { name: "Begin Mastery Check" }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("/api/participants/1/tasks/701/learning/begin-check"),
        expect.objectContaining({ method: "POST" }),
      );
    });
    expect(await screen.findByLabelText("Source-language prompt")).toHaveTextContent("house");
    expect(screen.getByRole("button", { name: "casa" })).toBeInTheDocument();
    expect(screen.queryByText(/Canonical answer/)).not.toBeInTheDocument();
  });

  it("resume with mastery_check_started_at enters mastery mode", async () => {
    writeStoredSession({ participantId: 1 });
    mockFetch({
      "/api/participants/1/experiments": [
        apiExperiment({
          id: 501,
          participant_id: 1,
          status: "active",
          tasks: [apiExperimentTask(1, "learning", 2, { mastery_check_started_at: "2026-08-02T01:00:00Z" })],
        }),
      ],
      "/api/participants/1/tasks/701/learning/materials": apiLearningMaterials({
        mastery_check_started_at: "2026-08-02T01:00:00Z",
      }),
      "/api/participants/1/tasks/701/learning/next": apiNextItem(),
    });

    render(<RealTaskStudyPage />);

    expect(await screen.findByText("Mastery Check")).toBeInTheDocument();
    expect(screen.getByLabelText("Source-language prompt")).toHaveTextContent("house");
  });

  it("clicking a recognition option submits a correct mastery answer and shows consecutive progress", async () => {
    writeStoredSession({ participantId: 1 });
    mockFetch({
      "/api/participants/1/experiments": [
        apiExperiment({
          id: 501,
          participant_id: 1,
          status: "active",
          tasks: [apiExperimentTask(1, "learning", 2, { mastery_check_started_at: "2026-08-02T01:00:00Z" })],
        }),
      ],
      "/api/participants/1/tasks/701/learning/materials": apiLearningMaterials({
        mastery_check_started_at: "2026-08-02T01:00:00Z",
      }),
      "/api/participants/1/tasks/701/learning/next": apiNextItem(),
      "/api/participants/1/tasks/701/learning/attempts": apiAttempt({ is_correct: true, consecutive_correct_count: 1 }),
    });

    render(<RealTaskStudyPage />);

    fireEvent.click(await screen.findByRole("button", { name: "casa" }));

    expect(await screen.findByText("Correct")).toBeInTheDocument();
    expect(screen.getByText("Consecutive correct: 1 / 2")).toBeInTheDocument();
  });

  it("incorrect mastery feedback shows the canonical answer", async () => {
    writeStoredSession({ participantId: 1 });
    mockFetch({
      "/api/participants/1/experiments": [
        apiExperiment({
          id: 501,
          participant_id: 1,
          status: "active",
          tasks: [apiExperimentTask(1, "learning", 2, { mastery_check_started_at: "2026-08-02T01:00:00Z" })],
        }),
      ],
      "/api/participants/1/tasks/701/learning/materials": apiLearningMaterials({
        mastery_check_started_at: "2026-08-02T01:00:00Z",
      }),
      "/api/participants/1/tasks/701/learning/next": apiNextItem(),
      "/api/participants/1/tasks/701/learning/attempts": apiAttempt({ is_correct: false, consecutive_correct_count: 0 }),
    });

    render(<RealTaskStudyPage />);

    fireEvent.click(await screen.findByRole("button", { name: "agua" }));

    expect(await screen.findByText("Incorrect")).toBeInTheDocument();
    expect(screen.getByText("Canonical answer: casa")).toBeInTheDocument();
  });

  it("duplicate pending mastery submissions are prevented", async () => {
    writeStoredSession({ participantId: 1 });
    const fetchSpy = vi.fn((input: RequestInfo | URL) => {
      const url = input.toString();
      if (url.includes("/api/participants/1/experiments")) {
        return Promise.resolve(mockResponse([
          apiExperiment({
            id: 501,
            participant_id: 1,
            status: "active",
            tasks: [apiExperimentTask(1, "learning", 2, { mastery_check_started_at: "2026-08-02T01:00:00Z" })],
          }),
        ]));
      }
      if (url.includes("/api/participants/1/tasks/701/learning/materials")) {
        return Promise.resolve(mockResponse(apiLearningMaterials({
          mastery_check_started_at: "2026-08-02T01:00:00Z",
        })));
      }
      if (url.includes("/api/participants/1/tasks/701/learning/next")) {
        return Promise.resolve(mockResponse(apiNextItem()));
      }
      if (url.includes("/api/participants/1/tasks/701/learning/attempts")) {
        return new Promise<Response>(() => {});
      }
      return Promise.resolve(mockResponse({}, false, 404));
    });
    vi.stubGlobal("fetch", fetchSpy);

    render(<RealTaskStudyPage />);

    const option = await screen.findByRole("button", { name: "casa" });
    fireEvent.click(option);
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "casa" })).toBeDisabled();
    });
    fireEvent.click(screen.getByRole("button", { name: "casa" }));

    expect(
      fetchSpy.mock.calls.filter((call) =>
        call[0].toString().includes("/api/participants/1/tasks/701/learning/attempts"),
      ),
    ).toHaveLength(1);
  });

  it("final mastery completion shows activation review without countdown", async () => {
    writeStoredSession({ participantId: 1 });
    mockFetch({
      "/api/participants/1/experiments": [
        apiExperiment({
          id: 501,
          participant_id: 1,
          status: "active",
          tasks: [apiExperimentTask(1, "learning", 2, { mastery_check_started_at: "2026-08-02T01:00:00Z" })],
        }),
      ],
      "/api/participants/1/tasks/701/learning/materials": apiLearningMaterials({
        mastery_check_started_at: "2026-08-02T01:00:00Z",
      }),
      "/api/participants/1/tasks/701/learning/next": apiNextItem(),
      "/api/participants/1/tasks/701/learning/attempts": apiAttempt({
        is_correct: true,
        consecutive_correct_count: 2,
        is_mastered: true,
        remaining_item_count: 0,
        task_status: "activation_review",
      }),
    });

    render(<RealTaskStudyPage />);

    fireEvent.click(await screen.findByRole("button", { name: "casa" }));
    await screen.findByText("Correct");
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));

    expect(await screen.findByText("Task Learning Complete")).toBeInTheDocument();
    expect(screen.getByText(/Activation Review is the next step/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Continue to Activation Review" })).toBeInTheDocument();
    expect(screen.queryByText(/countdown/i)).not.toBeInTheDocument();
  });

  it("activation route requires a participant session", async () => {
    mockFetch({});

    render(<ActivationReviewPage />);

    await waitFor(() => {
      expect(navigationMocks.replace).toHaveBeenCalledWith("/");
    });
  });

  it("opening activation route displays snapshots without anchoring automatically", async () => {
    writeStoredSession({ participantId: 1 });
    const fetchSpy = mockFetch({
      "/api/participants/1/tasks/701/activation-review": apiActivationReview(),
    });

    render(<ActivationReviewPage />);

    expect(await screen.findByLabelText("Source-language prompt")).toHaveTextContent("house");
    expect(screen.getByText("casa")).toBeInTheDocument();
    expect(screen.queryByLabelText("Target-language answer")).not.toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalledWith(
      expect.stringContaining("/activation-review/confirm"),
      expect.anything(),
    );
  });

  it("activation confirmation calls the API and advances progress", async () => {
    writeStoredSession({ participantId: 1 });
    const fetchSpy = mockFetch({
      "/api/participants/1/tasks/701/activation-review/confirm": apiActivationConfirm({ remaining_item_count: 1 }),
      "/api/participants/1/tasks/701/activation-review": [
        apiActivationReview(),
        apiActivationReview({ anchored_item_count: 1, first_anchored: true }),
      ],
    });

    render(<ActivationReviewPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Confirm and Start Interval" }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("/api/participants/1/tasks/701/activation-review/confirm"),
        expect.objectContaining({ method: "POST" }),
      );
    });
    expect(await screen.findByText("1 of 2 intervals started")).toBeInTheDocument();
    expect(screen.getByLabelText("Source-language prompt")).toHaveTextContent("water");
  });

  it("activation confirmation prevents duplicate pending submissions", async () => {
    writeStoredSession({ participantId: 1 });
    const fetchSpy = vi.fn((input: RequestInfo | URL) => {
      const url = input.toString();
      if (url.includes("/api/participants/1/tasks/701/activation-review/confirm")) {
        return new Promise<Response>(() => {});
      }
      if (url.includes("/api/participants/1/tasks/701/activation-review")) {
        return Promise.resolve(mockResponse(apiActivationReview()));
      }
      return Promise.resolve(mockResponse({}, false, 404));
    });
    vi.stubGlobal("fetch", fetchSpy);

    render(<ActivationReviewPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Confirm and Start Interval" }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Confirming..." })).toBeDisabled();
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirming..." }));

    expect(
      fetchSpy.mock.calls.filter((call) =>
        call[0].toString().includes("/api/participants/1/tasks/701/activation-review/confirm"),
      ),
    ).toHaveLength(1);
  });

  it("enter confirms activation review when appropriate", async () => {
    writeStoredSession({ participantId: 1 });
    const fetchSpy = mockFetch({
      "/api/participants/1/tasks/701/activation-review/confirm": apiActivationConfirm({ remaining_item_count: 1 }),
      "/api/participants/1/tasks/701/activation-review": [
        apiActivationReview(),
        apiActivationReview({ anchored_item_count: 1, first_anchored: true }),
      ],
    });

    render(<ActivationReviewPage />);

    await screen.findByText("casa");
    fireEvent.keyDown(screen.getByRole("button", { name: "Confirm and Start Interval" }), { key: "Enter" });

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("/activation-review/confirm"),
        expect.objectContaining({ method: "POST" }),
      );
    });
  });

  it("activation refresh resumes from the first unanchored item", async () => {
    writeStoredSession({ participantId: 1 });
    mockFetch({
      "/api/participants/1/tasks/701/activation-review": apiActivationReview({
        anchored_item_count: 1,
        first_anchored: true,
      }),
    });

    render(<ActivationReviewPage />);

    expect(await screen.findByLabelText("Source-language prompt")).toHaveTextContent("water");
    expect(screen.getByText("agua")).toBeInTheDocument();
  });

  it("final activation confirmation shows due time without unlocking another task", async () => {
    writeStoredSession({ participantId: 1 });
    mockFetch({
      "/api/participants/1/tasks/701/activation-review/confirm": apiActivationConfirm({
        remaining_item_count: 0,
        task_status: "waiting",
      }),
      "/api/participants/1/tasks/701/activation-review": apiActivationReview({
        anchored_item_count: 1,
        first_anchored: true,
      }),
    });

    render(<ActivationReviewPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Confirm and Start Interval" }));

    expect(await screen.findByText("Activation Complete")).toBeInTheDocument();
    expect(screen.getByText(/Delayed test scheduled/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Open Next Ready Task" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Target-language answer")).not.toBeInTheDocument();
  });

  it("waiting route loads backend schedule without frontend-authoritative due state", async () => {
    writeStoredSession({ participantId: 1 });
    mockFetch({
      "/api/participants/1/tasks/701/schedule": apiTaskSchedule({ status: "waiting", remaining_seconds: 120 }),
    });

    render(<WaitingTaskPage />);

    expect(await screen.findByText("Waiting")).toBeInTheDocument();
    expect(screen.getByText("2 minutes 0 seconds remaining")).toBeInTheDocument();
    expect(screen.getByText(/backend schedule is authoritative/)).toBeInTheDocument();
    expect(screen.queryByText("Stage 8 will provide the test interface")).not.toBeInTheDocument();
  });

  it("waiting route replaces content when backend reports due", async () => {
    writeStoredSession({ participantId: 1 });
    mockFetch({
      "/api/participants/1/tasks/701/schedule": apiTaskSchedule({ status: "due", delayed_test_available: true, remaining_seconds: 0 }),
    });

    render(<WaitingTaskPage />);

    expect(await screen.findByRole("heading", { name: "Delayed Test Due" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Start Delayed Test" })).toHaveAttribute("href", "/tasks/701/test");
    expect(screen.queryByLabelText("Target-language answer")).not.toBeInTheDocument();
  });

  it("waiting route links testing and completed delayed-test states", async () => {
    writeStoredSession({ participantId: 1 });
    mockFetch({
      "/api/participants/1/tasks/701/schedule": [
        apiTaskSchedule({ status: "testing", remaining_seconds: 0 }),
        apiTaskSchedule({ status: "completed", remaining_seconds: 0 }),
      ],
    });

    const { unmount } = render(<WaitingTaskPage />);

    expect(await screen.findByRole("link", { name: "Continue Delayed Test" })).toHaveAttribute("href", "/tasks/701/test");
    unmount();
    render(<WaitingTaskPage />);
    expect(await screen.findByRole("link", { name: "View Task Results" })).toHaveAttribute("href", "/tasks/701/test");
  });

  it("delayed-test route requires a participant session", async () => {
    mockFetch({});

    render(<RealDelayedTestPage />);

    await waitFor(() => {
      expect(navigationMocks.replace).toHaveBeenCalledWith("/");
    });
  });

  it("opening a due delayed-test route does not automatically start", async () => {
    writeStoredSession({ participantId: 1 });
    const fetchSpy = mockFetch({
      "/api/participants/1/experiments": [
        apiExperiment({
          id: 501,
          participant_id: 1,
          status: "active",
          tasks: [apiExperimentTask(1, "due", 2, { due_at: "2026-08-02T00:24:00Z" })],
        }),
      ],
      "/api/participants/1/tasks/701/delayed-test/progress": apiDelayedProgress({ status: "due" }),
    });

    render(<RealDelayedTestPage />);

    expect(await screen.findByRole("button", { name: "Start Delayed Recognition" })).toBeInTheDocument();
    expect(screen.getByText(/No correctness feedback/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Target-language answer")).not.toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalledWith(
      expect.stringContaining("/api/participants/1/tasks/701/delayed-test/start"),
      expect.anything(),
    );
  });

  it("starting a delayed test loads a prompt without answers or feedback", async () => {
    writeStoredSession({ participantId: 1 });
    const fetchSpy = mockFetch({
      "/api/participants/1/experiments": [
        apiExperiment({
          id: 501,
          participant_id: 1,
          status: "active",
          tasks: [apiExperimentTask(1, "due", 2, { due_at: "2026-08-02T00:24:00Z" })],
        }),
      ],
      "/api/participants/1/tasks/701/delayed-test/progress": apiDelayedProgress({ status: "due" }),
      "/api/participants/1/tasks/701/delayed-test/start": apiDelayedProgress({ status: "testing" }),
      "/api/participants/1/tasks/701/delayed-test/next": apiDelayedNext(),
    });

    render(<RealDelayedTestPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Start Delayed Recognition" }));

    expect(await screen.findByLabelText("Source-language prompt")).toHaveTextContent("house");
    expect(fetchSpy).toHaveBeenCalledWith(
      expect.stringContaining("/api/participants/1/tasks/701/delayed-test/start"),
      expect.objectContaining({ method: "POST" }),
    );
    expect(screen.getByRole("button", { name: "casa" })).toBeInTheDocument();
    expect(screen.queryByText("Correct")).not.toBeInTheDocument();
    expect(screen.queryByText("Canonical answer")).not.toBeInTheDocument();
  });

  it("delayed-test submission shows neutral recorded state and Enter advances", async () => {
    writeStoredSession({ participantId: 1 });
    mockFetch({
      "/api/participants/1/experiments": [
        apiExperiment({
          id: 501,
          participant_id: 1,
          status: "active",
          tasks: [apiExperimentTask(1, "testing", 2, { testing_started_at: "2026-08-02T00:25:00Z" })],
        }),
      ],
      "/api/participants/1/tasks/701/delayed-test/progress": apiDelayedProgress({ status: "testing" }),
      "/api/participants/1/tasks/701/delayed-test/next": [
        apiDelayedNext(),
        apiDelayedNext({
          task_item_id: 9002,
          item_order: 2,
          source_text: "water",
          answered_item_count: 1,
          remaining_item_count: 1,
          prompt_sequence_number: 2,
        }),
      ],
      "/api/participants/1/tasks/701/delayed-test/attempts": apiDelayedAttempt({
        answered_item_count: 1,
        remaining_item_count: 1,
      }),
    });

    render(<RealDelayedTestPage />);

    fireEvent.click(await screen.findByRole("button", { name: "casa" }));

    expect(await screen.findByText("Response recorded")).toBeInTheDocument();
    expect(screen.queryByText("Correct")).not.toBeInTheDocument();
    expect(screen.queryByText("casa")).not.toBeInTheDocument();

    fireEvent.keyDown(window, { key: "Enter" });
    expect(await screen.findByLabelText("Source-language prompt")).toHaveTextContent("water");
  });

  it("delayed-test completion shows aggregate results only", async () => {
    writeStoredSession({ participantId: 1 });
    mockFetch({
      "/api/participants/1/experiments": [
        apiExperiment({
          id: 501,
          participant_id: 1,
          status: "active",
          tasks: [apiExperimentTask(1, "testing", 2, { testing_started_at: "2026-08-02T00:25:00Z" })],
        }),
      ],
      "/api/participants/1/tasks/701/delayed-test/progress": apiDelayedProgress({ status: "testing" }),
      "/api/participants/1/tasks/701/delayed-test/next": apiDelayedNext(),
      "/api/participants/1/tasks/701/delayed-test/attempts": apiDelayedAttempt({
        answered_item_count: 2,
        remaining_item_count: 0,
        task_status: "completed",
        task_completed_at: "2026-08-02T00:28:00Z",
        experiment_status: "completed",
        experiment_completed_at: "2026-08-02T00:28:00Z",
      }),
      "/api/participants/1/tasks/701/delayed-test/results": apiDelayedResults(),
    });

    render(<RealDelayedTestPage />);

    fireEvent.click(await screen.findByRole("button", { name: "casa" }));
    fireEvent.click(await screen.findByRole("button", { name: "View Results" }));

    expect(await screen.findByRole("heading", { name: "Delayed Recognition Complete" })).toBeInTheDocument();
    expect(screen.getByText("50%")).toBeInTheDocument();
    expect(screen.getByText("1 of 2")).toBeInTheDocument();
    expect(screen.queryByText("task_item_id")).not.toBeInTheDocument();
    expect(screen.queryByText("user_answer")).not.toBeInTheDocument();
    expect(screen.queryByText("casa")).not.toBeInTheDocument();
  });

  it("experiment detail links activation waiting and due states correctly", async () => {
    writeStoredSession({ participantId: 1 });
    mockFetch({
      "/api/experiments/501": apiExperiment({
        id: 501,
        participant_id: 1,
        status: "active",
        tasks: [
          apiExperimentTask(1, "activation_review", 2, { mastered_item_count: 2, remaining_item_count: 0 }),
          apiExperimentTask(2, "waiting", 2, { due_at: "2026-08-02T02:00:00Z" }),
          apiExperimentTask(3, "due", 2, { due_at: "2026-08-02T02:00:00Z" }),
          apiExperimentTask(4, "ready", 2),
        ],
      }),
    });

    render(<ParticipantExperimentDetailPage />);

    expect(await screen.findByRole("link", { name: "Start Activation Review" })).toHaveAttribute("href", "/tasks/701/activation");
    expect(screen.getByRole("link", { name: "Waiting" })).toHaveAttribute("href", "/tasks/702/waiting");
    expect(screen.getByRole("link", { name: "Start Delayed Test" })).toHaveAttribute("href", "/tasks/703/test");
    expect(screen.getByRole("link", { name: "Start Learning" })).toHaveAttribute("href", "/tasks/704/study");
  });

  it("dashboard prioritizes due above activation review and learning", async () => {
    writeStoredSession({ participantId: 1, displayName: "Hao" });
    mockFetch({
      "/api/participants/1/experiments": [
        apiExperiment({
          id: 501,
          participant_id: 1,
          status: "active",
          tasks: [
            apiExperimentTask(1, "learning", 2),
            apiExperimentTask(2, "activation_review", 2, { mastered_item_count: 2, remaining_item_count: 0 }),
            apiExperimentTask(3, "due", 2),
          ],
        }),
      ],
    });

    render(<DashboardPage />);

    expect(await screen.findByText("Current task: Task 3, Delayed Test Due.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Continue Activation Review" })).toHaveAttribute("href", "/tasks/702/activation");
    expect(screen.getByRole("link", { name: "Start Delayed Test" })).toHaveAttribute("href", "/tasks/703/test");
  });

  it("dashboard prioritizes an active delayed test above due tasks", async () => {
    writeStoredSession({ participantId: 1, displayName: "Hao" });
    mockFetch({
      "/api/participants/1/experiments": [
        apiExperiment({
          id: 501,
          participant_id: 1,
          status: "active",
          tasks: [
            apiExperimentTask(1, "due", 2),
            apiExperimentTask(2, "testing", 2),
          ],
        }),
      ],
    });

    render(<DashboardPage />);

    expect(await screen.findByText("Current task: Task 2, Continue Delayed Test.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Continue Delayed Test" })).toHaveAttribute("href", "/tasks/702/test");
  });

  it("curve routes require a participant session", async () => {
    mockFetch({});

    render(<CurvesListPage />);

    await waitFor(() => {
      expect(navigationMocks.replace).toHaveBeenCalledWith("/");
    });
  });

  it("completed experiment loads ineligible curve state without fitting", async () => {
    writeStoredSession({ participantId: 1 });
    const fetchSpy = mockFetch({
      "/api/experiments/501": apiExperiment({
        id: 501,
        participant_id: 1,
        status: "completed",
        tasks: [apiExperimentTask(1, "completed", 2, { completed_at: "2026-08-02T00:30:00Z" })],
      }),
      "/api/participants/1/experiments/501/curve-eligibility": apiCurveEligibility({
        eligible: false,
        completed_time_point_count: 1,
        reasons: ["At least 5 completed time points are required; 1 available."],
      }),
    });

    render(<ParticipantExperimentDetailPage />);

    expect(await screen.findByText("More Data Required")).toBeInTheDocument();
    expect(screen.getByText(/1 \/ 5 completed time points/)).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalledWith(
      expect.stringContaining("/api/participants/1/experiments/501/curve-fit"),
      expect.anything(),
    );
  });

  it("generate personal curve requires action and navigates to curve detail", async () => {
    writeStoredSession({ participantId: 1 });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const fetchSpy = mockFetch({
      "/api/experiments/501": apiExperiment({
        id: 501,
        participant_id: 1,
        status: "completed",
        tasks: [apiExperimentTask(1, "completed", 2, { completed_at: "2026-08-02T00:30:00Z" })],
      }),
      "/api/participants/1/experiments/501/curve-eligibility": apiCurveEligibility({
        eligible: true,
      }),
      "/api/participants/1/experiments/501/curve-fit": apiCurve({ id: 801 }),
    });

    render(<ParticipantExperimentDetailPage />);

    const button = await screen.findByRole("button", { name: "Generate Personal Curve" });
    expect(fetchSpy).not.toHaveBeenCalledWith(
      expect.stringContaining("/api/participants/1/experiments/501/curve-fit"),
      expect.anything(),
    );
    fireEvent.click(button);

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("/api/participants/1/experiments/501/curve-fit"),
        expect.objectContaining({ method: "POST" }),
      );
      expect(navigationMocks.push).toHaveBeenCalledWith("/curves/801");
    });
  });

  it("completed experiment with existing curve links to curve detail", async () => {
    writeStoredSession({ participantId: 1 });
    mockFetch({
      "/api/experiments/501": apiExperiment({
        id: 501,
        participant_id: 1,
        status: "completed",
        tasks: [apiExperimentTask(1, "completed", 2, { completed_at: "2026-08-02T00:30:00Z" })],
      }),
      "/api/participants/1/experiments/501/curve-eligibility": apiCurveEligibility({
        eligible: true,
        existing_curve_id: 801,
      }),
    });

    render(<ParticipantExperimentDetailPage />);

    expect(await screen.findByRole("link", { name: "View Personal Curve" })).toHaveAttribute("href", "/curves/801");
  });

  it("curve list groups language pairs and shows newest versions first", async () => {
    writeStoredSession({ participantId: 1, displayName: "Hao" });
    navigationMocks.pathname = "/curves";
    mockFetch({
      "/api/participants/1/curves": [
        apiCurve({ id: 802, version: 2 }),
        apiCurve({ id: 801, version: 1 }),
        apiCurve({ id: 901, language_pair: apiPair(2, "English → Japanese", 80) }),
      ],
    });

    render(<CurvesListPage />);

    expect(await screen.findByRole("heading", { name: "Curve History" })).toBeInTheDocument();
    const firstTable = screen.getByRole("table", { name: "Japanese → English curve versions" });
    expect(within(firstTable).getAllByText(/V[12]/).map((node) => node.textContent)).toEqual(["V2", "V1"]);
    expect(screen.getByText("English → Japanese")).toBeInTheDocument();
  });

  it("curve detail displays fixed b, parameters, chart, table, and no raw answers", async () => {
    writeStoredSession({ participantId: 1, displayName: "Hao" });
    navigationMocks.pathname = "/curves/801";
    mockFetch({
      "/api/participants/1/curves/801": apiCurve({ id: 801, version: 1 }),
      "/api/participants/1/curves?language_pair_id=1": [
        apiCurve({ id: 802, version: 2 }),
        apiCurve({ id: 801, version: 1 }),
      ],
    });

    render(<CurveDetailPage />);

    expect(await screen.findByRole("heading", { name: "Personal Forgetting Curve V1" })).toBeInTheDocument();
    expect(screen.getByText("1 fixed")).toBeInTheDocument();
    expect(screen.getByText("R(t) = exp[-(t/T)^c]")).toBeInTheDocument();
    expect(screen.getByText("Retention time uses a configurable linear x-axis. Markers are aggregate observed points; the line is the fitted exponential-power curve.")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Fitted curve with observed aggregate markers" })).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Observed aggregate points" })).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Curve version history" })).toBeInTheDocument();
    expect(screen.queryByText("user_answer")).not.toBeInTheDocument();
    expect(screen.queryByText("canonical")).not.toBeInTheDocument();
    expect(screen.queryByText("target-1")).not.toBeInTheDocument();
  });

  it("dashboard shows curve eligibility state for completed experiments", async () => {
    writeStoredSession({ participantId: 1, displayName: "Hao" });
    mockFetch({
      "/api/participants/1/experiments": [
        apiExperiment({
          id: 501,
          participant_id: 1,
          status: "completed",
          tasks: [apiExperimentTask(1, "completed", 2, { completed_at: "2026-08-02T00:30:00Z" })],
        }),
      ],
      "/api/participants/1/experiments/501/curve-eligibility": apiCurveEligibility({
        eligible: true,
      }),
    });

    render(<DashboardPage />);

    expect(await screen.findByText("Curve Ready to Generate")).toBeInTheDocument();
  });

  it("shows learning feedback during study mode", () => {
    render(<StudyPage />);

    fireEvent.change(screen.getByLabelText("Target-language answer"), {
      target: { value: "book" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));

    expect(screen.getByText("Correct")).toBeInTheDocument();
    expect(screen.getByText("Canonical answer: book")).toBeInTheDocument();
    expect(screen.getByText("Consecutive correct: 1")).toBeInTheDocument();
  });

  it("supports keyboard submission in study mode", () => {
    render(<StudyPage />);

    const answerInput = screen.getByLabelText("Target-language answer");
    fireEvent.change(answerInput, { target: { value: "book" } });
    fireEvent.keyDown(answerInput, { key: "Enter" });

    expect(screen.getByText("Correct")).toBeInTheDocument();
  });

  it("does not reveal correctness feedback during delayed tests", () => {
    render(<DelayedTestPage />);

    fireEvent.change(screen.getByLabelText("Target-language answer"), {
      target: { value: "wronganswer" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));

    expect(screen.getByText("Response recorded")).toBeInTheDocument();
    expect(screen.queryByText("Correct")).not.toBeInTheDocument();
    expect(screen.queryByText("Incorrect")).not.toBeInTheDocument();
  });

  it("does not reveal canonical answers during delayed tests", () => {
    render(<DelayedTestPage />);

    fireEvent.change(screen.getByLabelText("Target-language answer"), {
      target: { value: "wronganswer" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));

    expect(screen.getByText("Response recorded")).toBeInTheDocument();
    expect(screen.queryByText(/Canonical answer/i)).not.toBeInTheDocument();
    expect(screen.queryByText("book")).not.toBeInTheDocument();
  });

  it("supports keyboard submission in delayed-test mode", () => {
    render(<DelayedTestPage />);

    const answerInput = screen.getByLabelText("Target-language answer");
    fireEvent.change(answerInput, { target: { value: "wronganswer" } });
    fireEvent.keyDown(answerInput, { key: "Enter" });

    expect(screen.getByText("Response recorded")).toBeInTheDocument();
  });

  it("research participant page calls the real API and sends search filters", async () => {
    const fetchSpy = mockFetch({
      "/api/research/participants": apiResearchParticipantList([
        apiResearchParticipantSummary(101),
      ]),
    });
    render(<ResearchParticipantsPage />);

    expect(await screen.findByRole("table", { name: "Real research participant list" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Search participants"), {
      target: { value: " p-alpha111 " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("/api/research/participants?"),
        expect.objectContaining({ cache: "no-store" }),
      );
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("search=p-alpha111"),
        expect.anything(),
      );
    });
    expect(screen.queryByText("Static mock participant list")).not.toBeInTheDocument();
  });

  it("research participant search sends numeric Internal ID queries", async () => {
    const fetchSpy = mockFetch({
      "/api/research/participants": apiResearchParticipantList([
        apiResearchParticipantSummary(101),
      ]),
    });
    render(<ResearchParticipantsPage />);

    await screen.findByRole("table", { name: "Real research participant list" });
    fireEvent.change(screen.getByLabelText("Search participants"), {
      target: { value: "101" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("search=101"),
        expect.anything(),
      );
    });
  });

  it("research participant search sends Display Name queries", async () => {
    const fetchSpy = mockFetch({
      "/api/research/participants": apiResearchParticipantList([
        apiResearchParticipantSummary(101),
      ]),
    });
    render(<ResearchParticipantsPage />);

    await screen.findByRole("table", { name: "Real research participant list" });
    fireEvent.change(screen.getByLabelText("Search participants"), {
      target: { value: "Alpha Research" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("search=Alpha+Research"),
        expect.anything(),
      );
    });
  });

  it("research participant pagination and real row links work", async () => {
    const fetchSpy = vi.fn((input: RequestInfo | URL) => {
      const url = input.toString();
      const pageTwo = url.includes("page=2");
      return Promise.resolve(
        mockResponse(
          apiResearchParticipantList(
            [apiResearchParticipantSummary(pageTwo ? 202 : 101)],
            { page: pageTwo ? 2 : 1, total_count: 20 },
          ),
        ),
      );
    });
    vi.stubGlobal("fetch", fetchSpy);

    render(<ResearchParticipantsPage />);

    expect(await screen.findByRole("link", { name: "Alpha Research" })).toHaveAttribute(
      "href",
      "/research/participants/101",
    );
    expect(screen.getByRole("link", { name: "P-ALPHA111" })).toHaveAttribute(
      "href",
      "/research/participants/101",
    );
    fireEvent.click(screen.getByText("101").closest("tr") as HTMLTableRowElement);
    expect(navigationMocks.push).toHaveBeenCalledWith("/research/participants/101");

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByRole("link", { name: "Beta Case" })).toHaveAttribute(
      "href",
      "/research/participants/202",
    );
  });

  it("research participant backend failure shows an error instead of mock records", async () => {
    mockFetch({
      "/api/research/participants": {
        ok: false,
        status: 500,
        body: { error: { code: "server_error", message: "Nope" } },
      },
    });

    render(<ResearchParticipantsPage />);

    expect(
      await screen.findByText("Research participants could not be loaded."),
    ).toBeInTheDocument();
    expect(screen.queryByText("Mina Park")).not.toBeInTheDocument();
  });

  it("participant detail loads real data and lists only returned experiments", async () => {
    mockFetch({
      "/api/research/participants/101": apiResearchParticipantDetail(),
    });

    render(
      await ParticipantDetailPage({
        params: Promise.resolve({ participantId: "101" }),
      }),
    );

    expect(screen.getByRole("heading", { name: "Alpha Research" })).toBeInTheDocument();
    expect(screen.getByText("Participant Code P-ALPHA111")).toBeInTheDocument();
    expect(screen.getByText("Official curve count")).toBeInTheDocument();
    const experimentsTable = screen.getByRole("table", {
      name: "Experiments for Alpha Research",
    });
    expect(within(experimentsTable).getByRole("link", { name: "501" })).toHaveAttribute(
      "href",
      "/research/experiments/501",
    );
    expect(screen.queryByText("999")).not.toBeInTheDocument();
  });

  it("participant detail displays real experiment and task summary counts", async () => {
    mockFetch({
      "/api/research/participants/101": apiResearchParticipantDetail(),
    });

    render(
      await ParticipantDetailPage({
        params: Promise.resolve({ participantId: "101" }),
      }),
    );

    expect(screen.getByText("Total experiments")).toBeInTheDocument();
    expect(screen.getByText("Task completion")).toBeInTheDocument();
    expect(screen.getByText("5 / 7")).toBeInTheDocument();
    expect(screen.getByText("Learning attempts")).toBeInTheDocument();
    expect(screen.getByText("Delayed responses")).toBeInTheDocument();
  });

  it("participant detail groups curve versions by real language pair", async () => {
    mockFetch({
      "/api/research/participants/101": apiResearchParticipantDetail({
        curves: [
          apiResearchCurveSummary({ id: 802, version: 2 }),
          apiResearchCurveSummary({ id: 801, version: 1 }),
          apiResearchCurveSummary({
            id: 901,
            version: 1,
            language_pair: apiPair(2, "English → Japanese", 80),
            trigger_experiment_id: 601,
          }),
        ],
      }),
    });

    render(
      await ParticipantDetailPage({
        params: Promise.resolve({ participantId: "101" }),
      }),
    );

    expect(
      screen.getByRole("table", { name: "Japanese → English research curve versions" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("table", { name: "English → Japanese research curve versions" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Personal Curve V2")).toBeInTheDocument();
  });

  it("experiment detail displays real task, retention, and delayed-recall aggregates", async () => {
    mockFetch({
      "/api/research/experiments/501": apiResearchExperiment(),
    });

    render(
      await ExperimentDetailPage({
        params: Promise.resolve({ experimentId: "501" }),
      }),
    );

    expect(screen.getByRole("heading", { name: "Experiment 501" })).toBeInTheDocument();
    expect(screen.getByText("Learning attempts")).toBeInTheDocument();
    expect(screen.getByText("Delayed responses")).toBeInTheDocument();
    expect(screen.getByText("Mean actual retention")).toBeInTheDocument();
    expect(screen.getByText("Task 1")).toBeInTheDocument();
    expect(screen.getAllByText("10 minutes").length).toBeGreaterThan(0);
    expect(screen.getAllByText("50%").length).toBeGreaterThan(0);
  });

  it("experiment detail shows all five returned task time-point records", async () => {
    mockFetch({
      "/api/research/experiments/501": apiResearchExperiment({
        tasks: [1, 2, 3, 4, 5].map((taskOrder) =>
          apiResearchTask({ id: 700 + taskOrder, task_order: taskOrder }),
        ),
      }),
    });

    render(
      await ExperimentDetailPage({
        params: Promise.resolve({ experimentId: "501" }),
      }),
    );

    for (const task of ["Task 1", "Task 2", "Task 3", "Task 4", "Task 5"]) {
      expect(screen.getByText(task)).toBeInTheDocument();
    }
  });

  it("completed research task accuracy is shown in the correct task row", async () => {
    mockFetch({
      "/api/research/experiments/501": apiResearchExperiment({
        tasks: [
          apiResearchTask({ task_order: 1, accuracy: 0.5 }),
          apiResearchTask({ id: 702, task_order: 2, accuracy: 1 }),
        ],
      }),
    });

    render(
      await ExperimentDetailPage({
        params: Promise.resolve({ experimentId: "501" }),
      }),
    );

    const taskOneRow = screen.getByText("Task 1").closest("tr");
    expect(taskOneRow).not.toBeNull();
    expect(within(taskOneRow as HTMLTableRowElement).getByText("50%")).toBeInTheDocument();
  });

  it("experiment detail displays real curve parameters and observed points", async () => {
    mockFetch({
      "/api/research/experiments/501": apiResearchExperiment(),
    });

    render(
      await ExperimentDetailPage({
        params: Promise.resolve({ experimentId: "501" }),
      }),
    );

    expect(screen.getByText("R(t) = exp[-(t/T)^c]")).toBeInTheDocument();
    expect(screen.getByText("1 fixed")).toBeInTheDocument();
    expect(screen.getAllByText("0.82").length).toBeGreaterThan(0);
    expect(
      screen.getByRole("table", { name: "Observed time points for curve version 1" }),
    ).toBeInTheDocument();
    expect(screen.getByText("78%")).toBeInTheDocument();
  });

  it("research experiment detail does not expose answers or vocabulary IDs", async () => {
    mockFetch({
      "/api/research/experiments/501": apiResearchExperiment(),
    });

    const { container } = render(
      await ExperimentDetailPage({
        params: Promise.resolve({ experimentId: "501" }),
      }),
    );

    expect(container).not.toHaveTextContent("user_answer");
    expect(container).not.toHaveTextContent("canonical_target_text");
    expect(container).not.toHaveTextContent("target-");
    expect(container).not.toHaveTextContent("vocabulary_item_id");
  });

  it("experiment without a curve displays real eligibility reasons", async () => {
    mockFetch({
      "/api/research/experiments/502": apiResearchExperiment({
        id: 502,
        curve: null,
        eligibility: apiCurveEligibility({
          eligible: false,
          completed_time_point_count: 1,
          valid_observation_count: 2,
          reasons: ["At least 5 completed time points are required; 1 available."],
        }),
        tasks: [apiResearchTask({ accuracy: null, status: "active" })],
      }),
    });

    render(
      await ExperimentDetailPage({
        params: Promise.resolve({ experimentId: "502" }),
      }),
    );

    expect(screen.getByText("No official curve")).toBeInTheDocument();
    expect(screen.getByText(/1 \/ 5 completed time points/)).toBeInTheDocument();
    expect(screen.getByText(/At least 5 completed time points/)).toBeInTheDocument();
    expect(screen.getByText("Not available")).toBeInTheDocument();
  });

  it("missing research records show not-found states", async () => {
    mockFetch({
      "/api/research/participants/999": {
        ok: false,
        status: 404,
        body: { error: { code: "participant_not_found", message: "Missing" } },
      },
      "/api/research/experiments/999": {
        ok: false,
        status: 404,
        body: { error: { code: "experiment_not_found", message: "Missing" } },
      },
    });

    render(
      await ParticipantDetailPage({
        params: Promise.resolve({ participantId: "999" }),
      }),
    );
    expect(screen.getByText("Participant not found")).toBeInTheDocument();

    render(
      await ExperimentDetailPage({
        params: Promise.resolve({ experimentId: "999" }),
      }),
    );
    expect(screen.getByText("Experiment not found")).toBeInTheDocument();
  });

  it("research routes do not access participant localStorage", async () => {
    mockFetch({
      "/api/research/participants/101": apiResearchParticipantDetail(),
      "/api/research/participants": apiResearchParticipantList([
        apiResearchParticipantSummary(101),
      ]),
      "/api/research/experiments/501": apiResearchExperiment(),
    });
    const getItemSpy = vi.spyOn(Storage.prototype, "getItem");
    const setItemSpy = vi.spyOn(Storage.prototype, "setItem");

    render(<ResearchParticipantsPage />);
    await screen.findByRole("table", { name: "Real research participant list" });
    render(
      await ParticipantDetailPage({
        params: Promise.resolve({ participantId: "101" }),
      }),
    );
    render(
      await ExperimentDetailPage({
        params: Promise.resolve({ experimentId: "501" }),
      }),
    );

    expect(getItemSpy).not.toHaveBeenCalled();
    expect(setItemSpy).not.toHaveBeenCalled();
  });

  it("research header mode does not access participant localStorage", () => {
    const getItemSpy = vi.spyOn(Storage.prototype, "getItem");
    const setItemSpy = vi.spyOn(Storage.prototype, "setItem");
    navigationMocks.pathname = "/research/languages";

    render(<AppHeader />);

    expect(screen.getByRole("link", { name: "Participants" })).toBeInTheDocument();
    expect(getItemSpy).not.toHaveBeenCalled();
    expect(setItemSpy).not.toHaveBeenCalled();
  });

  it("the no-session home header does not display Dashboard", () => {
    navigationMocks.pathname = "/";

    render(<AppHeader />);

    expect(screen.queryByRole("link", { name: "Dashboard" })).not.toBeInTheDocument();
  });

  it("the no-session home header does not display New Experiment", () => {
    navigationMocks.pathname = "/";

    render(<AppHeader />);

    expect(
      screen.queryByRole("link", { name: "New Experiment" }),
    ).not.toBeInTheDocument();
  });

  it("participant header shows Dashboard, New Experiment, and Switch", async () => {
    writeStoredSession({ displayName: "Hao" });
    navigationMocks.pathname = "/dashboard";

    render(<AppHeader />);

    expect(await screen.findByRole("link", { name: "Dashboard" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "New Experiment" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Switch Participant" })).toBeInTheDocument();
    expect(screen.getByText("Hao")).toBeInTheDocument();
  });

  it("dashboard without session redirects cleanly", async () => {
    render(<DashboardPage />);

    await waitFor(() => {
      expect(navigationMocks.replace).toHaveBeenCalledWith("/");
    });
    expect(screen.queryByText("Something went wrong")).not.toBeInTheDocument();
    expect(screen.queryByText("Retry")).not.toBeInTheDocument();
  });

  it("dashboard with session shows the stored Display Name and code", async () => {
    writeStoredSession({ displayName: "Hao", participantCode: "P-ABCD2345" });
    mockFetch({ "/api/participants/1/experiments": [] });

    render(<DashboardPage />);

    expect(await screen.findByRole("heading", { name: "Hao" })).toBeInTheDocument();
    expect(screen.getByText("Participant Code P-ABCD2345")).toBeInTheDocument();
  });

  it("dashboard does not show Mina Park as real participant data", async () => {
    writeStoredSession({ displayName: "Hao" });
    mockFetch({ "/api/participants/1/experiments": [] });

    render(<DashboardPage />);

    await screen.findByRole("heading", { name: "Hao" });
    expect(screen.queryByText("Mina Park")).not.toBeInTheDocument();
  });

  it("dashboard lists real experiments and hides new creation while nonterminal exists", async () => {
    writeStoredSession({ participantId: 1, displayName: "Hao" });
    mockFetch({
      "/api/participants/1/experiments": [
        apiExperiment({ id: 501, participant_id: 1, status: "active" }),
      ],
    });

    render(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getByText("Current experiment")).toBeInTheDocument();
    });
    expect(screen.getByRole("link", { name: "Open Experiment" })).toHaveAttribute(
      "href",
      "/experiments/501",
    );
    expect(
      screen.queryByRole("link", { name: "Create New Experiment" }),
    ).not.toBeInTheDocument();
  });

  it("dashboard offers Start Learning for every ready task after activation", async () => {
    writeStoredSession({ participantId: 1, displayName: "Hao" });
    mockFetch({
      "/api/participants/1/experiments": [
        apiExperiment({
          id: 501,
          participant_id: 1,
          status: "active",
          task_count: 5,
          tasks: [
            apiExperimentTask(1, "ready", 2),
            apiExperimentTask(2, "ready", 2),
            apiExperimentTask(3, "ready", 2),
            apiExperimentTask(4, "ready", 2),
            apiExperimentTask(5, "ready", 2),
          ],
        }),
      ],
    });

    render(<DashboardPage />);

    expect(await screen.findByText("Current task: Task 1, Start Learning.")).toBeInTheDocument();
    const startLinks = screen.getAllByRole("link", { name: "Start Learning" });
    expect(startLinks).toHaveLength(5);
    expect(startLinks.map((link) => link.getAttribute("href"))).toEqual([
      "/tasks/701/study",
      "/tasks/702/study",
      "/tasks/703/study",
      "/tasks/704/study",
      "/tasks/705/study",
    ]);
  });

  it("selects the nearest waiting delayed test by due timestamp", () => {
    const selected = selectNextDelayedTest(
      [
        apiExperimentTask(1, "waiting", 2, { due_at: "2026-08-09T13:00:00Z" }),
        apiExperimentTask(2, "ready", 2),
        apiExperimentTask(3, "waiting", 2, { due_at: "2026-08-09T12:30:00Z" }),
      ],
      Date.parse("2026-08-09T12:00:00Z"),
    );

    expect(selected).toMatchObject({
      taskId: 703,
      taskOrder: 3,
      dueAt: "2026-08-09T12:30:00Z",
      readyNow: false,
    });
  });

  it("does not select a fake future countdown when no waiting delayed test exists", () => {
    expect(
      selectNextDelayedTest(
        [
          apiExperimentTask(1, "ready", 2),
          apiExperimentTask(2, "completed", 2),
        ],
        Date.parse("2026-08-09T12:00:00Z"),
      ),
    ).toBeNull();
  });

  it("shows already-due delayed tests as ready now", () => {
    const selected = selectNextDelayedTest(
      [
        apiExperimentTask(1, "waiting", 2, { due_at: "2026-08-09T13:00:00Z" }),
        apiExperimentTask(2, "due", 2, { due_at: "2026-08-09T11:00:00Z" }),
      ],
      Date.parse("2026-08-09T12:00:00Z"),
    );

    expect(selected).toMatchObject({
      taskId: 702,
      taskOrder: 2,
      readyNow: true,
    });
  });

  it("formats delayed-test countdowns without giant hour counts", () => {
    expect(
      formatCountdown(
        2 * 86400 * 1000 + 3 * 3600 * 1000 + 14 * 60 * 1000 + 35 * 1000,
      ),
    ).toBe("2 days 03:14:35");
    expect(formatCountdown(-1000)).toBe("00:00:00");
  });

  it("renders the next delayed-test countdown and refreshes once at zero", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-08-09T12:00:00Z"));
    const refresh = vi.fn();

    render(
      <NextDelayedTestCountdown
        onDue={refresh}
        tasks={[
          apiExperimentTask(1, "waiting", 2, { due_at: "2026-08-09T12:00:05Z" }),
          apiExperimentTask(2, "ready", 2),
        ]}
      />,
    );

    expect(screen.getByText("Task 1")).toBeInTheDocument();
    expect(screen.getByText("Available in")).toBeInTheDocument();
    expect(screen.getByText("00:00:05")).toBeInTheDocument();
    expect(screen.getByText("Aug 9, 2026, 9:00 PM")).toBeInTheDocument();

    await act(async () => {
      vi.advanceTimersByTime(1000);
    });
    expect(screen.getByText("00:00:04")).toBeInTheDocument();

    await act(async () => {
      vi.advanceTimersByTime(5000);
    });
    expect(refresh).toHaveBeenCalledTimes(1);
    expect(screen.getByText("00:00:00")).toBeInTheDocument();

    await act(async () => {
      vi.advanceTimersByTime(5000);
    });
    expect(refresh).toHaveBeenCalledTimes(1);
    vi.useRealTimers();
  });

  it("the mock dashboard remains available at its demo route", () => {
    render(<DemoDashboardPage />);

    expect(screen.getByRole("heading", { name: "Mina Park" })).toBeInTheDocument();
    expect(screen.getByText(/Demo-only participant code/)).toBeInTheDocument();
  });

  it("forget session clears localStorage and redirects home", async () => {
    writeStoredSession();

    render(<SwitchParticipantPage />);
    await screen.findByText("Hao");
    fireEvent.click(screen.getByRole("button", { name: "Forget This Browser Session" }));

    expect(readStoredSession()).toBeNull();
    expect(navigationMocks.push).toHaveBeenCalledWith("/");
  });

  it("forget session does not call a participant-delete API", async () => {
    writeStoredSession();
    const fetchSpy = mockFetch({});

    render(<SwitchParticipantPage />);
    await screen.findByText("Hao");
    fireEvent.click(screen.getByRole("button", { name: "Forget This Browser Session" }));

    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("switch page without session shows create and resume choices", async () => {
    render(<SwitchParticipantPage />);

    expect(
      await screen.findByRole("link", { name: "Create New Participant" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Resume by Participant Code" }),
    ).toBeInTheDocument();
  });

  it("experiments new without session redirects cleanly", async () => {
    mockFetch({});

    render(<NewExperimentPage />);

    await waitFor(() => {
      expect(navigationMocks.replace).toHaveBeenCalledWith("/");
    });
    expect(screen.queryByText("Something went wrong")).not.toBeInTheDocument();
    expect(screen.queryByText("Retry")).not.toBeInTheDocument();
  });

  it("invalid localStorage JSON is cleared safely", async () => {
    window.localStorage.setItem("forgetting_curve_v2_participant_session", "{bad json");
    mockHealthyBackend();

    render(<Home />);

    expect(
      await screen.findByRole("link", { name: "Create New Participant" }),
    ).toBeInTheDocument();
    expect(readStoredSession()).toBeNull();
  });

  it("unsupported session version is cleared safely", async () => {
    writeStoredSession({ version: 999 });
    mockHealthyBackend();

    render(<Home />);

    expect(
      await screen.findByRole("link", { name: "Create New Participant" }),
    ).toBeInTheDocument();
    expect(readStoredSession()).toBeNull();
  });

  it("research landing page links to all management areas", () => {
    render(<ResearchLandingPage />);

    expect(screen.getByRole("link", { name: "Open Participants" })).toHaveAttribute("href", "/research/participants");
    expect(screen.getByRole("link", { name: "Open Languages" })).toHaveAttribute("href", "/research/languages");
    expect(screen.getByRole("link", { name: "Open Language Pairs" })).toHaveAttribute("href", "/research/language-pairs");
    expect(screen.getByRole("link", { name: "Open Vocabulary" })).toHaveAttribute("href", "/research/vocabulary");
  });

  it("research landing page shows export actions and privacy warning", () => {
    render(<ResearchLandingPage />);

    expect(screen.getByRole("button", { name: "Download Delayed Recall CSV" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Download Learning Attempts CSV" })).toBeInTheDocument();
    expect(screen.getByText("Local-only privacy warning")).toBeInTheDocument();
    expect(screen.getByText(/participant codes, aliases, answers/)).toBeInTheDocument();
  });

  it("delayed export downloads from the correct API and revokes the object URL", async () => {
    const download = mockCsvDownload("delayed_recall_export_20260803T000000Z.csv");

    render(<ResearchLandingPage />);
    fireEvent.click(screen.getByRole("button", { name: "Download Delayed Recall CSV" }));

    expect(await screen.findByText("Download prepared")).toBeInTheDocument();
    expect(download.fetchSpy).toHaveBeenCalledWith(
      expect.stringContaining("/api/research/exports/delayed-recall.csv"),
      expect.objectContaining({ headers: { Accept: "text/csv" } }),
    );
    expect(download.clickedFilename).toBe("delayed_recall_export_20260803T000000Z.csv");
    expect(download.revokeObjectURL).toHaveBeenCalledWith("blob:research-export");
  });

  it("learning export downloads from the correct API", async () => {
    const download = mockCsvDownload("learning_attempts_export_20260803T000000Z.csv");

    render(<ResearchLandingPage />);
    fireEvent.click(screen.getByRole("button", { name: "Download Learning Attempts CSV" }));

    expect(await screen.findByText("Download prepared")).toBeInTheDocument();
    expect(download.fetchSpy).toHaveBeenCalledWith(
      expect.stringContaining("/api/research/exports/learning-attempts.csv"),
      expect.objectContaining({ headers: { Accept: "text/csv" } }),
    );
    expect(download.clickedFilename).toBe("learning_attempts_export_20260803T000000Z.csv");
  });

  it("export backend failures show an accessible error", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 413,
        json: async () => ({
          error: {
            code: "export_row_limit_exceeded",
            message: "Apply filters before exporting.",
          },
        }),
      }),
    );

    render(<ResearchLandingPage />);
    fireEvent.click(screen.getByRole("button", { name: "Download Delayed Recall CSV" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Apply filters before exporting.");
  });

  it("export actions do not access participant localStorage", async () => {
    const download = mockCsvDownload("delayed_recall_export_20260803T000000Z.csv");
    const getItem = vi.spyOn(Storage.prototype, "getItem");
    const setItem = vi.spyOn(Storage.prototype, "setItem");
    const removeItem = vi.spyOn(Storage.prototype, "removeItem");

    render(<ResearchLandingPage />);
    fireEvent.click(screen.getByRole("button", { name: "Download Delayed Recall CSV" }));

    await screen.findByText("Download prepared");
    expect(download.fetchSpy).toHaveBeenCalled();
    expect(getItem).not.toHaveBeenCalled();
    expect(setItem).not.toHaveBeenCalled();
    expect(removeItem).not.toHaveBeenCalled();
  });

  it("language page loads real API data", async () => {
    mockFetch({ "/api/research/languages": [apiLanguage(1, "ja", "Japanese", "日本語")] });

    render(<ResearchLanguagesPage />);

    expect(await screen.findByText("ja")).toBeInTheDocument();
    expect(screen.getByDisplayValue("Japanese")).toBeInTheDocument();
  });

  it("language creation validates required fields", async () => {
    mockFetch({ "/api/research/languages": [] });

    render(<ResearchLanguagesPage />);
    await screen.findByText("No languages yet");
    fireEvent.click(screen.getByRole("button", { name: "Add Language" }));

    expect(screen.getByText("Language code, display name, and native name are required.")).toBeInTheDocument();
  });

  it("language update does not expose language-code editing and activation calls API", async () => {
    const fetchSpy = mockFetch({
      "/api/research/languages": [apiLanguage(1, "ja", "Japanese", "日本語")],
      "/api/research/languages/1": { ...apiLanguage(1, "ja", "Japanese", "日本語"), is_active: false },
    });

    render(<ResearchLanguagesPage />);
    await screen.findByText("ja");

    expect(screen.queryByLabelText("Language code for ja")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Deactivate" }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("/api/research/languages/1"),
        expect.objectContaining({ method: "PATCH" }),
      );
    });
  });

  it("pair page loads languages dynamically and blocks same source-target selection", async () => {
    mockFetch({
      "/api/research/languages": [apiLanguage(1, "ja", "Japanese", "日本語"), apiLanguage(2, "en", "English", "English")],
      "/api/research/language-pairs": [],
    });

    render(<ResearchLanguagePairsPage />);
    await waitFor(() => {
      expect(screen.getAllByRole("option", { name: "Japanese" }).length).toBeGreaterThan(0);
    });
    fireEvent.change(screen.getByLabelText("Target Language"), { target: { value: "1" } });
    fireEvent.click(screen.getByRole("button", { name: "Create Language Pair" }));

    expect(screen.getByText("Choose two different source and target languages.")).toBeInTheDocument();
  });

  it("pair source and target are not editable after creation", async () => {
    mockFetch({
      "/api/research/languages": [apiLanguage(1, "ja", "Japanese", "日本語"), apiLanguage(2, "en", "English", "English")],
      "/api/research/language-pairs": [apiPair(1, "Japanese → English", 3)],
    });

    render(<ResearchLanguagePairsPage />);

    await screen.findByDisplayValue("Japanese → English");
    const pairsTable = screen.getByRole("table", { name: "Research language-pair records" });
    expect(within(pairsTable).getByText("Japanese")).toBeInTheDocument();
    expect(within(pairsTable).getByText("English")).toBeInTheDocument();
    expect(screen.queryByLabelText("Source Language for pair 1")).not.toBeInTheDocument();
  });

  it("vocabulary page requires a selected language pair", async () => {
    mockFetch({ "/api/research/language-pairs": [] });

    render(<ResearchVocabularyPage />);

    expect(await screen.findByText("Choose a language pair before creating or listing vocabulary.")).toBeInTheDocument();
  });

  it("vocabulary search and active filter call the correct API query", async () => {
    const fetchSpy = mockFetch({
      "/api/research/language-pairs": [apiPair(1, "Japanese → English", 1)],
      "/api/research/vocabulary?language_pair_id=1&page=1&page_size=10": vocabularyList([]),
      "/api/research/vocabulary?language_pair_id=1&page=1&page_size=10&active=true&search=cat": vocabularyList([]),
    });

    render(<ResearchVocabularyPage />);
    await waitFor(() => {
      expect(
        screen.getAllByText((_, element) =>
          Boolean(element?.textContent?.includes("Active vocabulary count: 1")),
        ).length,
      ).toBeGreaterThan(0);
    });
    fireEvent.change(screen.getByLabelText("Search source or target text"), { target: { value: "cat" } });
    fireEvent.change(screen.getByLabelText("Status Filter"), { target: { value: "active" } });
    fireEvent.click(screen.getByRole("button", { name: "Search Vocabulary" }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("/api/research/vocabulary?language_pair_id=1&page=1&page_size=10&active=true&search=cat"),
        expect.anything(),
      );
    });
  });

  it("single vocabulary creation and deactivation work with mocked API responses", async () => {
    const item = { id: 7, language_pair_id: 1, source_text: "猫", canonical_target_text: "cat", is_active: true, created_at: "", updated_at: "" };
    const fetchSpy = mockFetch({
      "/api/research/language-pairs": [apiPair(1, "Japanese → English", 1)],
      "/api/research/vocabulary?language_pair_id=1&page=1&page_size=10": vocabularyList([item]),
      "/api/research/vocabulary": item,
      "/api/research/vocabulary/7": { ...item, is_active: false },
    });

    render(<ResearchVocabularyPage />);
    await screen.findByDisplayValue("猫");
    fireEvent.change(screen.getByLabelText("Source text — Japanese"), { target: { value: "犬" } });
    fireEvent.change(screen.getByLabelText("Canonical target text — English"), { target: { value: "dog" } });
    fireEvent.click(screen.getByRole("button", { name: "Create Vocabulary Item" }));
    fireEvent.click(screen.getByRole("button", { name: "Deactivate" }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(expect.stringContaining("/api/research/vocabulary"), expect.objectContaining({ method: "POST" }));
      expect(fetchSpy).toHaveBeenCalledWith(expect.stringContaining("/api/research/vocabulary/7"), expect.objectContaining({ method: "PATCH" }));
    });
  });

  it("import page waits for preview before uploading and displays row errors", async () => {
    const fetchSpy = mockFetch({
      "/api/language-pairs?active=true": [apiPair(1, "Japanese → English", 1)],
      "/api/research/vocabulary/import": importResult({ error_rows: 1 }),
    });

    render(<VocabularyImportPage />);
    await screen.findByRole("option", { name: "Japanese → English" });
    const file = new File(["source_text,canonical_target_text\n,cat\n"], "bad.csv", { type: "text/csv" });
    fireEvent.change(screen.getByLabelText("CSV or JSON file"), { target: { files: [file] } });
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Run Dry-Run Preview" }));

    expect(await screen.findByText("empty_source_text")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Import" })).toBeDisabled();
  });

  it("import execution displays inserted and skipped counts", async () => {
    mockFetch({
      "/api/language-pairs?active=true": [apiPair(1, "Japanese → English", 1)],
      "/api/research/vocabulary/import": [
        importResult({ error_rows: 0, inserted_rows: 0, skipped_duplicate_rows: 0 }),
        importResult({ error_rows: 0, inserted_rows: 2, skipped_duplicate_rows: 1 }),
      ],
    });

    render(<VocabularyImportPage />);
    await screen.findByRole("option", { name: "Japanese → English" });
    const file = new File(["source_text,canonical_target_text\n猫,cat\n"], "ok.csv", { type: "text/csv" });
    fireEvent.change(screen.getByLabelText("CSV or JSON file"), { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Run Dry-Run Preview" }));
    await screen.findByText("Preview");
    fireEvent.click(screen.getByRole("button", { name: "Import" }));

    expect(await screen.findByText(/Inserted 2; skipped duplicates 1/)).toBeInTheDocument();
  });
});

type MockMap = Record<string, unknown>;

function mockFetch(responses: MockMap) {
  const calls = new Map<string, number>();
  const fetchSpy = vi.fn((input: RequestInfo | URL) => {
    const url = input.toString();
    const key = Object.keys(responses)
      .sort((a, b) => b.length - a.length)
      .find((candidate) => url.includes(candidate));
    if (!key) {
      return Promise.resolve(mockResponse({}, false, 404));
    }
    const value = responses[key];
    const index = calls.get(key) ?? 0;
    calls.set(key, index + 1);
    const body = Array.isArray(value) && (
      key.includes("/import") ||
      key.includes("/activation-review") ||
      key.includes("/delayed-test") ||
      key.includes("/schedule")
    )
      ? value[Math.min(index, value.length - 1)]
      : value;
    if (isMockError(body)) {
      return Promise.resolve(mockResponse(body.body, body.ok, body.status));
    }
    return Promise.resolve(mockResponse(body, true, 200));
  });
  vi.stubGlobal("fetch", fetchSpy);
  return fetchSpy;
}

function isMockError(value: unknown): value is {
  ok: false;
  status: number;
  body: unknown;
} {
  return (
    Boolean(value) &&
    typeof value === "object" &&
    "ok" in value &&
    (value as { ok: unknown }).ok === false
  );
}

function mockResponse(body: unknown, ok = true, status = 200) {
  return {
    ok,
    status,
    json: async () => body,
  } as Response;
}

function mockCsvDownload(filename: string) {
  let clickedFilename = "";
  const fetchSpy = vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    blob: async () => new Blob(["\ufeffheader\nvalue\n"], { type: "text/csv" }),
    headers: new Headers({
      "Content-Disposition": `attachment; filename="${filename}"`,
    }),
  });
  vi.stubGlobal("fetch", fetchSpy);
  Object.defineProperty(URL, "createObjectURL", {
    configurable: true,
    value: vi.fn(() => "blob:research-export"),
  });
  Object.defineProperty(URL, "revokeObjectURL", {
    configurable: true,
    value: vi.fn(),
  });
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function () {
    clickedFilename = this.download;
  });
  return {
    fetchSpy,
    get clickedFilename() {
      return clickedFilename;
    },
    revokeObjectURL: URL.revokeObjectURL as ReturnType<typeof vi.fn>,
  };
}

function apiLanguage(id: number, code: string, display: string, native: string) {
  return {
    id,
    language_code: code,
    display_name: display,
    native_name: native,
    is_active: true,
    created_at: "2026-08-02T00:00:00Z",
    updated_at: "2026-08-02T00:00:00Z",
  };
}

function apiPair(id: number, displayName: string, count: number) {
  const [sourceName, targetName] = displayName.includes("→")
    ? displayName.split("→").map((part) => part.trim())
    : displayName.split(" to ").map((part) => part.trim());
  const source = apiLanguageSummary(sourceName || "Japanese");
  const target = apiLanguageSummary(targetName || "English");
  return {
    id,
    source_language: { id: 1, ...source },
    target_language: { id: 2, ...target },
    display_name: displayName,
    is_active: true,
    available_vocabulary_count: count,
    created_at: "2026-08-02T00:00:00Z",
    updated_at: "2026-08-02T00:00:00Z",
  };
}

function apiLanguageSummary(displayName: string) {
  const known: Record<string, { language_code: string; display_name: string; native_name: string }> = {
    English: { language_code: "en", display_name: "English", native_name: "English" },
    French: { language_code: "fr", display_name: "French", native_name: "Français" },
    German: { language_code: "de", display_name: "German", native_name: "Deutsch" },
    Japanese: { language_code: "ja", display_name: "Japanese", native_name: "日本語" },
    Korean: { language_code: "ko", display_name: "Korean", native_name: "한국어" },
    "Simplified Chinese": { language_code: "zh-CN", display_name: "Simplified Chinese", native_name: "简体中文" },
    Spanish: { language_code: "es", display_name: "Spanish", native_name: "Español" },
  };
  return known[displayName] ?? {
    language_code: displayName.toLowerCase().replace(/\s+/g, "-"),
    display_name: displayName,
    native_name: displayName,
  };
}

function apiParticipant(id: number, displayName: string, participantCode: string) {
  return {
    id,
    participant_code: participantCode,
    display_name: displayName,
    created_at: "2026-08-02T00:00:00Z",
    updated_at: "2026-08-02T00:00:00Z",
  };
}

function apiExperiment(overrides: Partial<{
  id: number;
  participant_id: number;
  status: "draft" | "active" | "completed" | "cancelled";
  task_count: number;
  assignment_frozen_at: string | null;
  tasks: unknown[];
}> = {}) {
  const status = overrides.status ?? "draft";
  const defaultTasks = [
    apiExperimentTask(1, status === "active" ? "ready" : "locked", status === "active" ? 1 : 0),
    apiExperimentTask(2, status === "active" ? "ready" : "locked", status === "active" ? 1 : 0),
  ];
  const tasks = overrides.tasks ?? defaultTasks;
  return {
    id: overrides.id ?? 501,
    participant_id: overrides.participant_id ?? 1,
    language_pair: apiPair(1, "Japanese → English", 160),
    status,
    task_count: overrides.task_count ?? tasks.length,
    items_per_task: 1,
    required_vocabulary_count: 2,
    available_vocabulary_count: 160,
    random_seed: 42,
    assignment_frozen_at: overrides.assignment_frozen_at ?? null,
    created_at: "2026-08-02T00:00:00Z",
    activated_at: status === "active" ? "2026-08-02T01:00:00Z" : null,
    completed_at: null,
    cancelled_at: status === "cancelled" ? "2026-08-02T01:00:00Z" : null,
    tasks,
  };
}

function apiExperimentTask(
  taskOrder: number,
  status: string,
  assignedItemCount: number,
  overrides: Partial<{
    mastered_item_count: number;
    remaining_item_count: number;
    total_attempt_count: number;
    correct_attempt_count: number;
    study_completed_at: string | null;
    mastery_check_started_at: string | null;
    activation_review_started_at: string | null;
    activated_at: string | null;
    due_at: string | null;
    testing_started_at: string | null;
    completed_at: string | null;
  }> = {},
) {
  return {
    id: 700 + taskOrder,
    task_order: taskOrder,
    interval_seconds: taskOrder === 1 ? 600 : 3600,
    status,
    assigned_item_count: assignedItemCount,
    mastered_item_count: overrides.mastered_item_count ?? 0,
    remaining_item_count: overrides.remaining_item_count ?? assignedItemCount,
    total_attempt_count: overrides.total_attempt_count ?? 0,
    correct_attempt_count: overrides.correct_attempt_count ?? 0,
    created_at: "2026-08-02T00:00:00Z",
    started_at: null,
    activation_review_started_at: overrides.activation_review_started_at ?? null,
    study_completed_at: overrides.study_completed_at ?? null,
    mastery_check_started_at: overrides.mastery_check_started_at ?? null,
    activated_at: overrides.activated_at ?? null,
    due_at: overrides.due_at ?? null,
    testing_started_at: overrides.testing_started_at ?? null,
    completed_at: overrides.completed_at ?? null,
  };
}

function apiLearningSummary(status: string) {
  return {
    participant_id: 1,
    experiment_id: 501,
    task_id: 701,
    language_pair: apiPair(1, "Japanese → English", 160),
    task_order: 1,
    interval_seconds: 600,
    status,
    item_count: 2,
    progress: apiLearningProgress({ task_status: status }),
  };
}

function apiLearningProgress(overrides: Partial<{
  task_status: string;
  mastered_item_count: number;
  remaining_item_count: number;
  total_attempt_count: number;
  correct_attempt_count: number;
  study_completed_at: string | null;
  mastery_check_started_at: string | null;
  activation_review_started_at: string | null;
}> = {}) {
  return {
    participant_id: 1,
    experiment_id: 501,
    task_id: 701,
    item_count: 2,
    mastered_item_count: overrides.mastered_item_count ?? 0,
    remaining_item_count: overrides.remaining_item_count ?? 2,
    total_attempt_count: overrides.total_attempt_count ?? 0,
    correct_attempt_count: overrides.correct_attempt_count ?? 0,
    task_status: overrides.task_status ?? "learning",
    started_at: "2026-08-02T00:05:00Z",
    study_completed_at: overrides.study_completed_at ?? null,
    mastery_check_started_at: overrides.mastery_check_started_at ?? null,
    activation_review_started_at: overrides.activation_review_started_at ?? null,
  };
}

function apiLearningMaterials(overrides: Partial<{
  mastery_check_started_at: string | null;
}> = {}) {
  return {
    participant_id: 1,
    experiment_id: 501,
    task_id: 701,
    language_pair: apiPair(1, "Japanese → English", 160),
    task_order: 1,
    interval_seconds: 600,
    item_count: 2,
    started_at: "2026-08-02T00:05:00Z",
    study_completed_at: overrides.mastery_check_started_at
      ? "2026-08-02T00:10:00Z"
      : null,
    mastery_check_started_at: overrides.mastery_check_started_at ?? null,
    activation_review_started_at: null,
    materials: [
      {
        task_item_id: 9001,
        item_order: 1,
        source_text_snapshot: "house",
        canonical_target_text_snapshot: "casa",
        is_mastered: false,
      },
      {
        task_item_id: 9002,
        item_order: 2,
        source_text_snapshot: "water",
        canonical_target_text_snapshot: "agua",
        is_mastered: false,
      },
    ],
  };
}

function apiNextItem() {
  return {
    task_item_id: 9001,
    item_order: 1,
    source_text: "house",
    answer_options: ["casa", "agua", "gato", "libro"],
    attempt_count: 0,
    consecutive_correct_count: 0,
    mastery_threshold: 2,
    progress: apiLearningProgress({
      mastery_check_started_at: "2026-08-02T00:10:00Z",
    }),
  };
}

function apiAttempt(overrides: Partial<{
  is_correct: boolean;
  consecutive_correct_count: number;
  is_mastered: boolean;
  remaining_item_count: number;
  task_status: string;
}> = {}) {
  const remaining = overrides.remaining_item_count ?? 2;
  const status = overrides.task_status ?? "learning";
  return {
    attempt_id: 77,
    is_correct: overrides.is_correct ?? true,
    canonical_target_text: "casa",
    normalized_answer: "casa",
    normalized_canonical_answer: "casa",
    attempt_count: 1,
    correct_count: overrides.is_correct === false ? 0 : 1,
    consecutive_correct_count: overrides.consecutive_correct_count ?? 1,
    is_mastered: overrides.is_mastered ?? false,
    mastered_at: overrides.is_mastered ? "2026-08-02T00:11:00Z" : null,
    mastered_item_count: 2 - remaining,
    remaining_item_count: remaining,
    mastery_threshold: 2,
    task_status: status,
    progress: apiLearningProgress({
      task_status: status,
      mastered_item_count: 2 - remaining,
      remaining_item_count: remaining,
      total_attempt_count: 1,
      correct_attempt_count: overrides.is_correct === false ? 0 : 1,
      mastery_check_started_at: "2026-08-02T00:10:00Z",
      activation_review_started_at:
        status === "activation_review" ? "2026-08-02T00:12:00Z" : null,
    }),
  };
}

function apiActivationReview(overrides: Partial<{
  anchored_item_count: number;
  first_anchored: boolean;
  status: string;
  activated_at: string | null;
  due_at: string | null;
}> = {}) {
  const firstAnchored = overrides.first_anchored ?? false;
  const anchored = overrides.anchored_item_count ?? (firstAnchored ? 1 : 0);
  return {
    participant_id: 1,
    experiment_id: 501,
    task_id: 701,
    language_pair: apiPair(1, "Japanese → English", 160),
    task_order: 1,
    interval_seconds: 600,
    status: overrides.status ?? "activation_review",
    total_item_count: 2,
    anchored_item_count: anchored,
    remaining_item_count: 2 - anchored,
    activation_review_started_at: "2026-08-02T00:12:00Z",
    activated_at: overrides.activated_at ?? null,
    due_at: overrides.due_at ?? null,
    items: [
      {
        task_item_id: 9001,
        item_order: 1,
        source_text: "house",
        canonical_target_text: "casa",
        is_anchored: firstAnchored,
        anchor_at: firstAnchored ? "2026-08-02T00:13:00Z" : null,
        scheduled_at: firstAnchored ? "2026-08-02T00:23:00Z" : null,
      },
      {
        task_item_id: 9002,
        item_order: 2,
        source_text: "water",
        canonical_target_text: "agua",
        is_anchored: false,
        anchor_at: null,
        scheduled_at: null,
      },
    ],
  };
}

function apiActivationConfirm(overrides: Partial<{
  remaining_item_count: number;
  task_status: string;
  next_unlocked_task_id: number | null;
}> = {}) {
  const remaining = overrides.remaining_item_count ?? 1;
  const status = overrides.task_status ?? (remaining === 0 ? "waiting" : "activation_review");
  return {
    task_item_id: remaining === 0 ? 9002 : 9001,
    anchor_at: "2026-08-02T00:14:00Z",
    scheduled_at: "2026-08-02T00:24:00Z",
    anchored_item_count: 2 - remaining,
    remaining_item_count: remaining,
    task_status: status,
    task_activated_at: status === "waiting" ? "2026-08-02T00:14:00Z" : null,
    task_due_at: status === "waiting" ? "2026-08-02T00:24:00Z" : null,
    next_unlocked_task_id: overrides.next_unlocked_task_id ?? null,
  };
}

function apiTaskSchedule(overrides: Partial<{
  status: string;
  remaining_seconds: number;
  delayed_test_available: boolean;
}> = {}) {
  const status = overrides.status ?? "waiting";
  return {
    participant_id: 1,
    experiment_id: 501,
    task_id: 701,
    language_pair: apiPair(1, "Japanese → English", 160),
    task_order: 1,
    status,
    interval_seconds: 600,
    activated_at: "2026-08-02T00:14:00Z",
    due_at: "2026-08-02T00:24:00Z",
    remaining_seconds: overrides.remaining_seconds ?? 120,
    total_item_count: 2,
    earliest_anchor_at: "2026-08-02T00:13:00Z",
    latest_anchor_at: "2026-08-02T00:14:00Z",
    earliest_scheduled_at: "2026-08-02T00:23:00Z",
    latest_scheduled_at: "2026-08-02T00:24:00Z",
    delayed_test_available: overrides.delayed_test_available ?? status === "due",
  };
}

function apiDelayedProgress(overrides: Partial<{
  status: string;
  answered_item_count: number;
  remaining_item_count: number;
  completed_at: string | null;
}> = {}) {
  const answered = overrides.answered_item_count ?? 0;
  const remaining = overrides.remaining_item_count ?? 2 - answered;
  return {
    participant_id: 1,
    experiment_id: 501,
    task_id: 701,
    task_order: 1,
    status: overrides.status ?? "due",
    interval_seconds: 600,
    total_item_count: answered + remaining,
    answered_item_count: answered,
    remaining_item_count: remaining,
    testing_started_at:
      overrides.status === "testing" || overrides.status === "completed"
        ? "2026-08-02T00:25:00Z"
        : null,
    completed_at: overrides.completed_at ?? null,
  };
}

function apiDelayedNext(overrides: Partial<{
  task_item_id: number;
  item_order: number;
  source_text: string;
  answer_options: string[];
  answered_item_count: number;
  remaining_item_count: number;
  prompt_sequence_number: number;
}> = {}) {
  const answered = overrides.answered_item_count ?? 0;
  const remaining = overrides.remaining_item_count ?? 2 - answered;
  return {
    task_item_id: overrides.task_item_id ?? 9001,
    item_order: overrides.item_order ?? 1,
    source_text: overrides.source_text ?? "house",
    answer_options: overrides.answer_options ?? ["casa", "agua", "gato", "libro"],
    answered_item_count: answered,
    remaining_item_count: remaining,
    total_item_count: answered + remaining,
    prompt_sequence_number: overrides.prompt_sequence_number ?? answered + 1,
  };
}

function apiDelayedAttempt(overrides: Partial<{
  answered_item_count: number;
  remaining_item_count: number;
  task_status: string;
  task_completed_at: string | null;
  experiment_status: string;
  experiment_completed_at: string | null;
}> = {}) {
  const status = overrides.task_status ?? "testing";
  return {
    attempt_id: 88,
    response_recorded: true,
    answered_item_count: overrides.answered_item_count ?? 1,
    remaining_item_count: overrides.remaining_item_count ?? 1,
    task_status: status,
    task_completed_at: overrides.task_completed_at ?? null,
    experiment_status: overrides.experiment_status ?? "active",
    experiment_completed_at: overrides.experiment_completed_at ?? null,
  };
}

function apiDelayedResults(overrides: Partial<{
  accuracy: number;
  correct_count: number;
  total_item_count: number;
}> = {}) {
  const total = overrides.total_item_count ?? 2;
  const correct = overrides.correct_count ?? 1;
  return {
    participant_id: 1,
    experiment_id: 501,
    task_id: 701,
    task_order: 1,
    language_pair: apiPair(1, "Japanese → English", 160),
    planned_interval_seconds: 600,
    total_item_count: total,
    correct_count: correct,
    incorrect_count: total - correct,
    accuracy: overrides.accuracy ?? correct / total,
    testing_started_at: "2026-08-02T00:25:00Z",
    completed_at: "2026-08-02T00:28:00Z",
    min_actual_retention_seconds: 610,
    max_actual_retention_seconds: 650,
    mean_actual_retention_seconds: 630,
    median_actual_retention_seconds: 630,
    mean_lateness_seconds: 30,
    valid_observation_count: total,
    excluded_observation_count: 0,
  };
}

function apiCurveEligibility(overrides: Partial<{
  eligible: boolean;
  completed_time_point_count: number;
  distinct_interval_count: number;
  valid_observation_count: number;
  correct_observation_count: number;
  incorrect_observation_count: number;
  reasons: string[];
  existing_curve_id: number | null;
}> = {}) {
  return {
    eligible: overrides.eligible ?? true,
    completed_time_point_count: overrides.completed_time_point_count ?? 5,
    required_time_point_count: 5,
    distinct_interval_count: overrides.distinct_interval_count ?? 5,
    valid_observation_count: overrides.valid_observation_count ?? 20,
    correct_observation_count: overrides.correct_observation_count ?? 12,
    incorrect_observation_count: overrides.incorrect_observation_count ?? 8,
    reasons: overrides.reasons ?? [],
    existing_curve_id: overrides.existing_curve_id ?? null,
  };
}

function apiCurve(overrides: Partial<{
  id: number;
  version: number;
  language_pair: ReturnType<typeof apiPair>;
}> = {}) {
  const version = overrides.version ?? 1;
  return {
    id: overrides.id ?? 801,
    participant: {
      id: 1,
      participant_code: "P-ABCD2345",
      display_name: "Hao",
    },
    language_pair: overrides.language_pair ?? apiPair(1, "Japanese → English", 160),
    trigger_experiment: {
      id: 501 + version,
      completed_at: "2026-08-02T00:30:00Z",
      status: "completed",
    },
    version,
    model_name: `Hao · Japanese → English · Personal Curve V${version}`,
    formula: "R(t) = exp[-(t/T)^c]",
    initial_retention_b: 1,
    initial_retention_is_fixed: true,
    time_scale_T_seconds: 1234.5,
    shape_c: 0.82,
    valid_observation_count: 20,
    completed_time_point_count: 5,
    distinct_planned_interval_count: 5,
    negative_log_likelihood: 8.75,
    converged: true,
    optimizer_name: "bounded-coordinate-golden-log-parameters",
    fitted_at: "2026-08-02T00:35:00Z",
    observed_points: [
      {
        id: 1,
        point_order: 1,
        planned_interval_seconds: 60,
        representative_actual_retention_seconds: 70,
        minimum_actual_retention_seconds: 65,
        maximum_actual_retention_seconds: 80,
        correct_count: 4,
        total_count: 5,
        observed_retention_rate: 0.8,
        predicted_retention_rate: 0.78,
      },
      {
        id: 2,
        point_order: 2,
        planned_interval_seconds: 600,
        representative_actual_retention_seconds: 650,
        minimum_actual_retention_seconds: 620,
        maximum_actual_retention_seconds: 700,
        correct_count: 3,
        total_count: 5,
        observed_retention_rate: 0.6,
        predicted_retention_rate: 0.58,
      },
    ],
  };
}

function apiResearchParticipantSummary(
  id: number,
  overrides: Partial<{
    display_name: string;
    participant_code: string;
    language_pairs: ReturnType<typeof apiPair>[];
    latest_experiment_status: string | null;
  }> = {},
) {
  const isBeta = id === 202;
  return {
    id,
    display_name:
      overrides.display_name ?? (isBeta ? "Beta Case" : "Alpha Research"),
    participant_code:
      overrides.participant_code ?? (isBeta ? "P-BETA222" : "P-ALPHA111"),
    created_at: "2026-08-02T00:00:00Z",
    experiment_count: isBeta ? 1 : 2,
    completed_experiment_count: 1,
    active_experiment_count: isBeta ? 0 : 1,
    cancelled_experiment_count: 0,
    language_pairs: overrides.language_pairs ?? [apiPair(1, "Japanese → English", 160)],
    latest_experiment_id: isBeta ? 601 : 501,
    latest_experiment_status: overrides.latest_experiment_status ?? "completed",
    latest_experiment_created_at: "2026-08-02T00:00:00Z",
    completed_task_count: 5,
    total_task_count: isBeta ? 5 : 7,
    curve_count: 1,
    latest_curve_id: 801,
    latest_curve_version: 1,
    latest_curve_fitted_at: "2026-08-02T00:35:00Z",
  };
}

function apiResearchParticipantList(
  items: Array<ReturnType<typeof apiResearchParticipantSummary>>,
  overrides: Partial<{
    page: number;
    page_size: number;
    total_count: number;
  }> = {},
) {
  return {
    items,
    page: overrides.page ?? 1,
    page_size: overrides.page_size ?? 10,
    total_count: overrides.total_count ?? items.length,
  };
}

function apiResearchCurveSummary(overrides: Partial<{
  id: number;
  version: number;
  language_pair: ReturnType<typeof apiPair>;
  trigger_experiment_id: number;
}> = {}) {
  return {
    id: overrides.id ?? 801,
    language_pair: overrides.language_pair ?? apiPair(1, "Japanese → English", 160),
    version: overrides.version ?? 1,
    trigger_experiment_id: overrides.trigger_experiment_id ?? 501,
    initial_retention_b: 1,
    initial_retention_is_fixed: true,
    time_scale_T_seconds: 1234.5,
    shape_c: 0.82,
    valid_observation_count: 20,
    completed_time_point_count: 5,
    negative_log_likelihood: 8.75,
    converged: true,
    fitted_at: "2026-08-02T00:35:00Z",
  };
}

function apiResearchExperimentSummary(overrides: Partial<{
  id: number;
  language_pair: ReturnType<typeof apiPair>;
  status: string;
  latest_curve_id: number | null;
  latest_curve_version: number | null;
}> = {}) {
  return {
    id: overrides.id ?? 501,
    language_pair: overrides.language_pair ?? apiPair(1, "Japanese → English", 160),
    status: overrides.status ?? "completed",
    task_count: 5,
    items_per_task: 2,
    completed_task_count: 5,
    active_or_pending_task_count: 0,
    required_vocabulary_count: 10,
    learning_attempt_count: 10,
    delayed_recall_attempt_count: 10,
    valid_observation_count: 9,
    correct_delayed_recall_count: 5,
    delayed_recall_accuracy: 0.5,
    created_at: "2026-08-02T00:00:00Z",
    activated_at: "2026-08-02T00:05:00Z",
    completed_at: "2026-08-02T01:00:00Z",
    cancelled_at: null,
    latest_curve_id: overrides.latest_curve_id ?? 801,
    latest_curve_version: overrides.latest_curve_version ?? 1,
  };
}

function apiResearchParticipantDetail(overrides: Partial<{
  curves: ReturnType<typeof apiResearchCurveSummary>[];
  experiments: ReturnType<typeof apiResearchExperimentSummary>[];
}> = {}) {
  const curves = overrides.curves ?? [apiResearchCurveSummary()];
  const experiments = overrides.experiments ?? [
    apiResearchExperimentSummary(),
    apiResearchExperimentSummary({
      id: 502,
      status: "active",
      latest_curve_id: null,
      latest_curve_version: null,
    }),
  ];
  return {
    participant: {
      id: 101,
      display_name: "Alpha Research",
      participant_code: "P-ALPHA111",
      created_at: "2026-08-02T00:00:00Z",
      updated_at: "2026-08-02T00:00:00Z",
    },
    summary: {
      experiment_count: experiments.length,
      completed_experiment_count: 1,
      active_experiment_count: 1,
      cancelled_experiment_count: 0,
      total_task_count: 7,
      completed_task_count: 5,
      learning_attempt_count: 10,
      delayed_recall_attempt_count: 10,
      valid_delayed_observation_count: 9,
      curve_count: curves.length,
      language_pairs: [apiPair(1, "Japanese → English", 160)],
      latest_status: "active",
    },
    experiments,
    curves,
  };
}

function apiResearchTask(overrides: Partial<{
  id: number;
  task_order: number;
  status: string;
  accuracy: number | null;
}> = {}) {
  return {
    id: overrides.id ?? 701,
    task_order: overrides.task_order ?? 1,
    interval_seconds: 600,
    status: overrides.status ?? "completed",
    assigned_item_count: 2,
    mastered_item_count: 2,
    anchored_item_count: 2,
    learning_attempt_count: 2,
    delayed_recall_attempt_count: 2,
    correct_delayed_recall_count: 1,
    incorrect_delayed_recall_count: 1,
    accuracy: overrides.accuracy === undefined ? 0.5 : overrides.accuracy,
    started_at: "2026-08-02T00:00:00Z",
    mastery_check_started_at: "2026-08-02T00:10:00Z",
    activation_review_started_at: "2026-08-02T00:12:00Z",
    activated_at: "2026-08-02T00:14:00Z",
    due_at: "2026-08-02T00:24:00Z",
    testing_started_at: "2026-08-02T00:25:00Z",
    completed_at: "2026-08-02T00:28:00Z",
    earliest_anchor_at: "2026-08-02T00:13:00Z",
    latest_anchor_at: "2026-08-02T00:14:00Z",
    earliest_scheduled_at: "2026-08-02T00:23:00Z",
    latest_scheduled_at: "2026-08-02T00:24:00Z",
    minimum_actual_retention_seconds: 610,
    maximum_actual_retention_seconds: 650,
    mean_actual_retention_seconds: 630,
    median_actual_retention_seconds: 630,
    mean_lateness_seconds: 30,
    valid_observation_count: 2,
    excluded_observation_count: 0,
  };
}

function apiResearchExperiment(overrides: Partial<{
  id: number;
  tasks: ReturnType<typeof apiResearchTask>[];
  curve: ReturnType<typeof apiCurve> | null;
  eligibility: ReturnType<typeof apiCurveEligibility> | null;
}> = {}) {
  return {
    id: overrides.id ?? 501,
    participant: {
      id: 101,
      display_name: "Alpha Research",
      participant_code: "P-ALPHA111",
    },
    language_pair: apiPair(1, "Japanese → English", 160),
    status: "completed",
    task_count: 5,
    items_per_task: 2,
    required_vocabulary_count: 10,
    random_seed: 42,
    assignment_frozen_at: "2026-08-02T00:00:00Z",
    created_at: "2026-08-02T00:00:00Z",
    activated_at: "2026-08-02T00:05:00Z",
    completed_at: "2026-08-02T01:00:00Z",
    cancelled_at: null,
    summary: {
      completed_task_count: 5,
      learning_attempt_count: 10,
      delayed_recall_attempt_count: 10,
      valid_observation_count: 9,
      excluded_observation_count: 1,
      correct_delayed_recall_count: 5,
      incorrect_delayed_recall_count: 5,
      delayed_recall_accuracy: 0.5,
      minimum_actual_retention_seconds: 610,
      maximum_actual_retention_seconds: 650,
      mean_actual_retention_seconds: 630,
      median_actual_retention_seconds: 630,
      mean_lateness_seconds: 30,
    },
    tasks: overrides.tasks ?? [
      apiResearchTask(),
      apiResearchTask({ id: 702, task_order: 2 }),
    ],
    curve: overrides.curve === undefined ? apiCurve() : overrides.curve,
    eligibility: overrides.eligibility === undefined ? null : overrides.eligibility,
  };
}

function writeStoredSession(
  overrides: Partial<{
    participantId: number;
    participantCode: string;
    displayName: string;
    version: number;
  }> = {},
) {
  window.localStorage.setItem(
    "forgetting_curve_v2_participant_session",
    JSON.stringify({
      version: overrides.version ?? 1,
      participantId: overrides.participantId ?? 1,
      participantCode: overrides.participantCode ?? "P-ABCD2345",
      displayName: overrides.displayName ?? "Hao",
    }),
  );
}

function readStoredSession() {
  const rawValue = window.localStorage.getItem(
    "forgetting_curve_v2_participant_session",
  );
  return rawValue ? JSON.parse(rawValue) : null;
}

function vocabularyList(items: unknown[]) {
  return {
    items,
    page: 1,
    page_size: 10,
    total_count: items.length,
    active_count: items.length,
    inactive_count: 0,
  };
}

function importResult(overrides: Partial<{
  error_rows: number;
  inserted_rows: number;
  skipped_duplicate_rows: number;
}>) {
  const errorRows = overrides.error_rows ?? 0;
  return {
    language_pair_id: 1,
    file_name: "sample.csv",
    dry_run: (overrides.inserted_rows ?? 0) === 0,
    total_rows: 1,
    valid_rows: errorRows ? 0 : 1,
    inserted_rows: overrides.inserted_rows ?? 0,
    skipped_duplicate_rows: overrides.skipped_duplicate_rows ?? 0,
    error_rows: errorRows,
    errors: errorRows
      ? [{ row_number: 2, field: "source_text", error_code: "empty_source_text", message: "Source text is required." }]
      : [],
    preview_rows: errorRows
      ? []
      : [{ row_number: 2, source_text: "猫", canonical_target_text: "cat", is_active: true, action: "insert" }],
  };
}
