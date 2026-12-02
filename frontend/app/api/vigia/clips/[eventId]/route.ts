import { handler, methodNotAllowed } from '@/lib/handlers';
export const runtime='nodejs';
export const dynamic='force-dynamic';
export const revalidate=0;
export async function GET(request:Request,context:{params:Promise<{eventId:string}>}) { return handler('clip')(request,(await context.params).eventId); }
export const HEAD=methodNotAllowed;
export const POST=methodNotAllowed;
export const PUT=methodNotAllowed;
export const PATCH=methodNotAllowed;
export const DELETE=methodNotAllowed;
export const OPTIONS=methodNotAllowed;
