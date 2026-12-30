const BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function parse(res: Response) {
  if (res.ok) return res;
  let msg = res.statusText;
  try {
    const j = await res.json();
    msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
  } catch {}
  if (res.status === 401 && typeof window !== "undefined" && !location.pathname.startsWith("/login")) {
    location.href = "/login";
  }
  throw new ApiError(res.status, msg);
}

export async function api<T = any>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...rest } = init;
  const res = await fetch(BASE + path, {
    credentials: "include",
    ...rest,
    headers: { ...(json !== undefined ? { "Content-Type": "application/json" } : {}), ...headers },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  });
  await parse(res);
  return res.headers.get("content-type")?.includes("json") ? res.json() : (res as any);
}

export async function download(path: string, filename: string) {
  const res = await fetch(BASE + path, { credentials: "include" });
  await parse(res);
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

/** Upload with progress (fetch has no upload progress). */
export function uploadForm(path: string, form: FormData, onProgress: (pct: number) => void): Promise<any> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", BASE + path);
    xhr.withCredentials = true;
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(Math.round((e.loaded / e.total) * 100));
    xhr.onload = () => {
      let body: any = {};
      try { body = JSON.parse(xhr.responseText); } catch {}
      if (xhr.status >= 200 && xhr.status < 300) resolve(body);
      else reject(new ApiError(xhr.status, typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail || xhr.statusText)));
    };
    xhr.onerror = () => reject(new ApiError(0, "Network error. Is the backend running?"));
    xhr.send(form);
  });
}
