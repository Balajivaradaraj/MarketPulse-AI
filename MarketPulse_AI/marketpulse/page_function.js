// Runs inside Apify Web Scraper's browser context. No credentials or private groups.
async function pageFunction(context) {
  const u = context.request.userData || {};
  const clean = s => String(s || '').replace(/\s+/g, ' ').trim();
  const get = sel => { for (const x of sel) { const e=document.querySelector(x); if(e && clean(e.innerText||e.textContent)) return clean(e.innerText||e.textContent); } return ''; };
  const meta = name => document.querySelector('meta[property="'+name+'"],meta[name="'+name+'"]')?.content || '';
  // Discover actual Naver discussion post links from public boards.
  if(u.source==='Naver Finance' && (/board\.naver$/.test(location.pathname)||/\/discussion\/?$/.test(location.pathname))){
    const urls=[...new Set([...document.querySelectorAll('a[href]')].map(a=>a.href)
        .filter(h=>h.includes('board_read.naver')||/\/discussion\/[^/?#]+/.test(h)))].slice(0,8);
    for(const url of urls) await context.enqueueRequest({url,userData:u});
    return {url:location.href,source:u.source,tickers:u.tickers,listing:true,links_found:urls.length};
  }
  const schema=[];
  const walk = x => { if(!x || typeof x!=='object')return; if(Array.isArray(x)){x.forEach(walk);return;} if(x['@type'])schema.push(x); for(const k of ['@graph','mainEntity','sharedContent'])walk(x[k]); };
  document.querySelectorAll('script[type="application/ld+json"]').forEach(e=>{try{walk(JSON.parse(e.textContent));}catch(_){}});
  const post=schema.find(x=>/DiscussionForumPosting|SocialMediaPosting|Article|BlogPosting/i.test(String(x['@type'])) && (x.articleBody||x.text||x.description))||{};
  const title=clean(post.headline||get(['h1','.view_se .title','.article-header h3','[class*="postTitle"]'])||meta('og:title'));
  const sels={
    'LIHKG':['[class*="message-body"]','[class*="post-content"]','article [class*="content"]'],
    'Moomoo':['[class*="feed-content"]','[class*="post-content"]','[class*="article-content"]','article'],
    'Naver Finance':['#body','.view_se .view','[class*="post_content"]','.view_se'],
    'Blind':['.article-view-contents','.article-content','[class*="articleContent"]','[class*="post-content"]','article']
  };
  let body=clean(post.articleBody||post.text||get(sels[u.source]||[]));
  // Metadata is a useful best-effort fallback, never the entire page/navigation.
  if(!body)body=clean(post.description||meta('og:description')||meta('description'));
  const stamp=post.datePublished||meta('article:published_time')||
      document.querySelector('time[datetime]')?.getAttribute('datetime')||
      get(['.view_se .date','.article-info .date','[class*="published"]','[class*="post-time"]','[class*="date"]','time']);
  const vicinity=clean((document.body?.innerText||'').slice(0,16000));
  const count = (...patterns) => { for(const p of patterns) {const m=vicinity.match(p); if(m)return m[1];}return null; };
  const interactions={};
  for(const v of [].concat(post.interactionStatistic||[])) { if(v?.interactionType) interactions[JSON.stringify(v.interactionType)]=v.userInteractionCount; }
  const statistic=k=>Object.entries(interactions).find(([name])=>name.toLowerCase().includes(k))?.[1]??null;
  return {url: location.href, requested_url:context.request.url, source:u.source, tickers:u.tickers,
    title, text:body, published_at:stamp, page_excerpt:vicinity.slice(0,1800),
    likes:statistic('like')??count(/(?:좋아요수|点赞|讚好|Likes?)\s*([\d,.]+\s*[KkMm萬万천만]?)/i),
    reposts:statistic('share')??count(/(?:转发|轉發|공유|Shares?|Reposts?)\s*([\d,.]+\s*[KkMm萬万천만]?)/i),
    views:statistic('view')??count(/(?:조회수|浏览|瀏覽|Views?)\s*([\d,.]+\s*[KkMm萬万천만]?)/i,/([\d,.]+\s*[KkMm萬万천만]?)\s*(?:Views?|次浏览|次瀏覽)/i),
    followers:count(/(?:粉丝|粉絲|팔로워|Followers?)\s*([\d,.]+\s*[KkMm萬万천만]?)/i,/([\d,.]+\s*[KkMm萬万천만]?)\s*(?:Followers?|粉丝|粉絲)/i),
    observed_at:new Date().toISOString()};
}
