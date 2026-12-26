// 백엔드 API를 부르는 공통 함수. 주소, 헤더, 오류 해석을 여기서만 다룬다.

const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000"
).replace(/\/$/, "");

type ApiErrorPayload = {
  error?: {
    message?: string;
    field_errors?: Array<{ message?: string }>;
  };
};

export class ApiError extends Error {
  /** status는 HTTP 상태 코드다. 서버에 연결하지 못했으면 0이다. */
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = "ApiError";
  }
}

type RequestMessages = {
  /** 서버에 연결하지 못했을 때 보여줄 문구 */
  offline: string;
  /** 서버가 오류 문구를 주지 않았을 때 보여줄 문구 */
  failed: string;
  /** true면 서버가 알려준 입력 항목별 오류 문구를 먼저 보여준다. */
  preferFieldMessage?: boolean;
};

/** 기능별 안내 문구를 정해 요청 함수를 만든다. */
export function createApiRequest(messages: RequestMessages) {
  return async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
    // 파일 업로드(FormData)의 Content-Type은 브라우저가 정해야 한다.
    const headers = init?.body instanceof FormData
      ? init.headers
      : { "Content-Type": "application/json", ...init?.headers };
    let response: Response;
    try {
      response = await fetch(`${API_BASE_URL}${path}`, { ...init, headers });
    } catch {
      throw new ApiError(messages.offline, 0);
    }

    if (!response.ok) {
      const payload = (await response.json().catch(() => null)) as ApiErrorPayload | null;
      const fieldMessage = messages.preferFieldMessage
        ? payload?.error?.field_errors?.[0]?.message
        : undefined;
      throw new ApiError(
        fieldMessage ?? payload?.error?.message ?? messages.failed,
        response.status,
      );
    }
    if (response.status === 204) return undefined as T;
    return response.json() as Promise<T>;
  };
}

export function httpStatusOf(error: unknown) {
  return error instanceof ApiError ? error.status : undefined;
}
