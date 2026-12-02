import 'server-only';
import { HttpError, json, privateHeaders } from './errors';
import { upstream, validateIfRange } from './upstream';
const MAX=256*1024*1024;
export async function clipResponse(runId:string,eventId:string,range:string|undefined,signal:AbortSignal,ifRange?:string) {
  const response=await upstream('clip',{run_id:runId},eventId,range,signal,ifRange);
  const reject=async(status:number,code:string)=>{await response.body?.cancel();throw new HttpError(status,code);};
  if(response.status===404) {await response.body?.cancel(); return json({error:'clip_unavailable',retryable:true},404,{'Retry-After':'2'});}
  if(response.status===416) {
    const cr=response.headers.get('content-range');
    await response.body?.cancel();
    // The tested Starlette version emits "*/N" on 416. Normalize only this narrow legacy form.
    const total=cr && /^(?:bytes )?\*\/(\d+)$/.exec(cr)?.[1];
    if(!range || total===undefined || total===null || !Number.isSafeInteger(Number(total))) throw new HttpError(502,'invalid_upstream');
    return json({error:'range_not_satisfiable'},416,{'Content-Range':'bytes */'+Number(total),'Accept-Ranges':'bytes'});
  }
  if(![200,206].includes(response.status)) return reject(502,'upstream_unavailable');
  const length=response.headers.get('content-length'),contentRange=response.headers.get('content-range');
  if(response.headers.get('content-type')?.split(';')[0].trim().toLowerCase()!=='video/mp4' || !response.body || response.headers.get('content-encoding')) return reject(502,'invalid_upstream');
  if(!length || !/^\d+$/.test(length) || !Number.isSafeInteger(Number(length)) || Number(length)<1 || Number(length)>MAX) return reject(502,'invalid_upstream');
  // Expose only validated representation validators, never arbitrary upstream headers.
  function validator(name:'etag'|'last-modified') {
    const value=response.headers.get(name);
    if(value===null || (name==='etag')!==value.startsWith('"')) return undefined;
    try {return validateIfRange(value);} catch {return undefined;}
  }
  const etag=validator('etag'),lastModified=validator('last-modified');
  if(response.status===206) {
    if(ifRange && (ifRange.startsWith('"')?etag:lastModified)!==ifRange) return reject(502,'invalid_upstream');
    const parts=contentRange && /^bytes (\d+)-(\d+)\/(\d+)$/.exec(contentRange);
    if(!range || !parts) return reject(502,'invalid_upstream');
    const [start,end,total]=parts.slice(1).map(Number);
    if(![start,end,total].every(Number.isSafeInteger) || start>end || end>=total || end-start+1!==Number(length)) return reject(502,'invalid_upstream');
    const [a,b]=range.slice(6).split('-');
    if(a ? start!==Number(a) || end!==(b?Math.min(Number(b),total-1):total-1) : start!==Math.max(0,total-Number(b)) || end!==total-1) return reject(502,'invalid_upstream');
  // Conditional Range can legitimately fall back to the complete 200 representation.
  // An unconditional Range ignored by upstream remains a controlled error as before.
  } else if(contentRange || (range && !ifRange)) return reject(502,'invalid_upstream');
  const headers:Record<string,string>={...privateHeaders,'Content-Type':'video/mp4','Content-Length':length,'Accept-Ranges':'bytes','Content-Disposition':'inline; filename="vigia-clip.mp4"'};
  if(contentRange) headers['Content-Range']=contentRange;
  if(etag) headers['ETag']=etag;
  if(lastModified) headers['Last-Modified']=lastModified;
  const reader=response.body.getReader();let count=0;
  const stream=new ReadableStream<Uint8Array>({
    async pull(controller) {
      try {
        const {done,value}=await reader.read();
        if(done) {if(count!==Number(length)) throw Error(); controller.close();return;}
        count+=value.byteLength;if(count>Number(length) || count>MAX) throw Error();
        controller.enqueue(value);
      } catch {await reader.cancel().catch(()=>{});controller.error(new Error('clip_stream_failed'));}
    },async cancel(){await reader.cancel().catch(()=>{});}
  });
  return new Response(stream,{status:response.status,headers});
}
