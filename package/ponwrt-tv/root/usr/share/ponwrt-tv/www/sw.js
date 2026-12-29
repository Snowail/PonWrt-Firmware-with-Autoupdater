/* SPDX-License-Identifier: Apache-2.0 */
// Static immutable application shell only. Never persist playlists, video,
// API responses, credentials, manifests/segments from other origins.
'use strict';
const CACHE='ponwrt-tv-shell-v0.1.0-r8-lan-large-segment1';
const names=['./','./index.html','./app.css?v=6','./app.js?v=8','./manifest.webmanifest','./icon-192.png','./icon-512.png','./vendor/mpegts.js','./vendor/hls.js'];
const urls=new Set(names.map(n=>new URL(n,self.registration.scope).href));
// Refresh every exact static asset from its origin during installation.
 // Unversioned root/index may otherwise come from the previous HTTP-cache
 // response even when the new service worker has installed successfully.
 const preload=names.map(n=>new Request(new URL(n,self.registration.scope).href,{cache:'reload'}));
 self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(preload)).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('ponwrt-tv-shell-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{
 if(e.request.method!=='GET'||!urls.has(e.request.url))return;
 e.respondWith(caches.open(CACHE).then(async c=>{const old=await c.match(e.request);if(old)return old;const res=await fetch(e.request);if(res.ok&&res.type!=='opaque')await c.put(e.request,res.clone());return res}));
});
