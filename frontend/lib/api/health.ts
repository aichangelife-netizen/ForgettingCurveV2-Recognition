export type HealthStatus = {
  status: string;
  service: string;
};

const DEFAULT_BACKEND_API_URL = "http://127.0.0.1:8000";

export function backendApiUrl(): string {
  return (
    process.env.NEXT_PUBLIC_BACKEND_API_URL?.replace(/\/$/, "") ??
    DEFAULT_BACKEND_API_URL
  );
}

export async function getBackendHealth(): Promise<HealthStatus> {
  const response = await fetch(`${backendApiUrl()}/health`, {
    headers: {
      Accept: "application/json",
    },
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(`Health check failed with status ${response.status}`);
  }

  return response.json() as Promise<HealthStatus>;
}
