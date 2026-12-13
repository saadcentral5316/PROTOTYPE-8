export async function onRequest(context) {
  const origin = context.env.API_ORIGIN;
  if (!origin) return new Response(JSON.stringify({error:"API_ORIGIN is not configured"}), {status:503,headers:{"content-type":"application/json"}});
  const incoming = new URL(context.request.url);
  const target = new URL(incoming.pathname.replace(/^\/api/, "") + incoming.search, origin);
  const headers = new Headers(context.request.headers);
  headers.delete("host");
  const req = new Request(target, {method:context.request.method, headers, body:["GET","HEAD"].includes(context.request.method)?undefined:context.request.body, redirect:"manual"});
  const response = await fetch(req);
  const outHeaders = new Headers(response.headers);
  outHeaders.delete("content-length");
  return new Response(response.body,{status:response.status,statusText:response.statusText,headers:outHeaders});
}
