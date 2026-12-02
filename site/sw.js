// オフラインでも路線図を開けるようにする Service Worker
// - アプリ本体・data.json: ネット優先（更新がすぐ届くように）。つながらなければ保存したものを使う
// - MapLibre とフォントは同梱（同じサイトのファイルとしてネット優先で保存）
// - 地理院タイル: 保存しない（そのまま通す）
const CACHE='rosenzu-v3';  // 同じドメインの別アプリ（tokyo-rosenzu / shutoken-rosenzu）とキャッシュを分ける
const CORE=['./','./data.json','./licenses.html','./vendor/maplibre-gl/maplibre-gl.mjs','./vendor/maplibre-gl/maplibre-gl-shared.mjs','./vendor/maplibre-gl/maplibre-gl-worker.mjs','./vendor/maplibre-gl/maplibre-gl.css','./fonts/zkgn-400.woff2','./fonts/zkgn-500.woff2','./fonts/zkgn-700.woff2','./manifest.webmanifest','./icons/icon-192.png','./icons/icon-512.png','./icons/apple-touch-icon.png','./icons/favicon-32.png'];
const STATIC=/^https:\/\/(cdn\.jsdelivr\.net\/npm\/maplibre-gl@|fonts\.googleapis\.com\/|fonts\.gstatic\.com\/|maps\.gsi\.go\.jp\/xyz\/noto-jp\/)/;

self.addEventListener('install',e=>{e.waitUntil(caches.open(CACHE).then(c=>c.addAll(CORE)).then(()=>self.skipWaiting()))});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k.startsWith('rosenzu-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',e=>{
  const r=e.request;if(r.method!=='GET')return;
  const u=new URL(r.url);
  if(u.origin===location.origin){
    e.respondWith(fetch(r).then(res=>{if(res.ok){const cp=res.clone();caches.open(CACHE).then(c=>c.put(r,cp))}return res})
      .catch(()=>caches.match(r,{ignoreSearch:true}).then(m=>m||caches.match('./'))));
  }else if(STATIC.test(r.url)){
    e.respondWith(caches.match(r).then(m=>m||fetch(r).then(res=>{if(res.ok||res.type==='opaque'){const cp=res.clone();caches.open(CACHE).then(c=>c.put(r,cp))}return res})));
  }
});
