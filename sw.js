// Haalt de app vers op en valt zonder internet terug op de laatste versie. Bestanden in _expo en assets en de productlijsten hebben een unieke naam en komen uit de cache.
const KAST="sportdomein-app";
self.addEventListener("install",e=>{self.skipWaiting();e.waitUntil((async()=>{
  const k=await caches.open(KAST);const r=await fetch("/sportdomein/",{cache:"no-cache"});const h=await r.clone().text();await k.put("/sportdomein/",r);
  await Promise.all([...h.matchAll(/(?:src|href)="(\/sportdomein\/[^"]+)"/g)].map(m=>k.add(m[1])));
})())});
self.addEventListener("activate",e=>e.waitUntil(self.clients.claim()));
self.addEventListener("fetch",e=>{
  const r=e.request,u=new URL(r.url);
  if(r.method!=="GET"||u.origin!==location.origin||!u.pathname.startsWith("/sportdomein/"))return;
  const sleutel=r.mode==="navigate"?"/sportdomein/":r;
  e.respondWith((async()=>{
    const k=await caches.open(KAST);const lijst=u.pathname.match(/\/producten-\w+-/);const vast=!!lijst||/\/(_expo|assets)\//.test(u.pathname);
    if(vast){const c=await k.match(sleutel);if(c)return c}
    const stop=new AbortController(),t=setTimeout(()=>stop.abort(),5000);
    try{const res=await fetch(r.url,{cache:vast?"default":"no-cache",signal:stop.signal});if(res.ok){if(lijst)for(const o of await k.keys())if(o.url.includes(lijst[0])&&o.url!==r.url)await k.delete(o);k.put(sleutel,res.clone())}return res}
    catch(f){const c=await k.match(sleutel);if(c)return c;throw f}finally{clearTimeout(t)}
  })());
});
