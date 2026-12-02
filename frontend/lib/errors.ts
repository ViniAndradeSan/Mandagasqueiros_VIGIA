import 'server-only';
export class HttpError extends Error {
  constructor(public status: number, public code: string) { super(code); }
}
export const privateHeaders = { 'Cache-Control':'private, no-store', 'Vary':'Cookie', 'X-Content-Type-Options':'nosniff' };
export function json(body: unknown, status=200, extra: Record<string,string>={}) {
  return Response.json(body,{status,headers:{...privateHeaders,...extra}});
}
export function failure(error: unknown) {
  return error instanceof HttpError ? json({error:error.code},error.status) : json({error:'internal_error'},500);
}
export function methodNotAllowed() { return json({error:'method_not_allowed'},405,{'Allow':'GET'}); }
