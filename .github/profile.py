"""Refresh aggregate profile data. Only public, original repositories supply language bytes."""
import json, os, urllib.request
from collections import Counter
from datetime import date, timedelta, datetime, timezone
from pathlib import Path

QUERY = """query($start:DateTime!, $end:DateTime!, $cursor:String){
  user(login:"therealsarahw"){
    contributionsCollection(from:$start,to:$end){
      contributionCalendar{weeks{contributionDays{date contributionCount}}}
    }
    repositories(first:50,after:$cursor,ownerAffiliations:[OWNER],privacy:PUBLIC,isFork:false){
      pageInfo{hasNextPage endCursor}
      nodes{stargazerCount languages(first:100,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}
    }
  }
}"""

def collect(today):
    variables = dict(start=str(today-timedelta(days=13))+'T00:00:00Z',end=str(today)+'T23:59:59Z')
    counts, languages = Counter(), Counter()
    stars = repos = 0
    while True:
        req = urllib.request.Request('https://api.github.com/graphql',
            json.dumps(dict(query=QUERY,variables=variables)).encode(),
            {'Authorization':'Bearer '+os.environ['GH_TOKEN'],'Content-Type':'application/json'})
        with urllib.request.urlopen(req, timeout=40) as res:
            data = json.load(res)
        if data.get('errors'):
            raise RuntimeError('GitHub could not return complete profile totals')
        user = data['data']['user']
        for week in user['contributionsCollection']['contributionCalendar']['weeks']:
            for day in week['contributionDays']:
                counts[date.fromisoformat(day['date'])] = day['contributionCount']
        page = user['repositories']
        for repo in page['nodes']:
            repos += 1
            stars += repo['stargazerCount']
            for edge in repo['languages']['edges']:
                languages[edge['node']['name']] += edge['size']
        if not page['pageInfo']['hasNextPage']:
            break
        variables['cursor'] = page['pageInfo']['endCursor']
    for key, query in [('issues','is:issue'), ('prs','is:pr')]:
        url = 'https://api.github.com/search/issues?q=author:therealsarahw+is:public+'+query+'&per_page=1'
        with urllib.request.urlopen(urllib.request.Request(url, headers={'Authorization':'Bearer '+os.environ['GH_TOKEN']}), timeout=25) as res:
            variables[key] = json.load(res)['total_count']
    days = [today-timedelta(days=i) for i in reversed(range(14))]
    if not all(d in counts for d in days):
        raise ValueError('Incomplete calendar')
    return days, [counts[d] for d in days], repos, stars, languages, variables["issues"], variables["prs"]

def render(days, counts, repos, stars, languages, issues, prs):
    current = counts[-7:]
    peak = max(current)
    total = sum(current)
    delta = total - sum(counts[:7])
    best = ', '.join(d.strftime('%a') for d,n in zip(days[-7:], current) if n == peak) if peak else '—'
    lang = ' · '.join(f'{k} {v/sum(languages.values()):.1%}' for k,v in languages.most_common(5)) or 'No language data yet'
    svg = ['''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 700 235">
<style>text{font:600 17px system-ui;fill:#542f82;text-anchor:middle}
.bg{fill:#f6f0ff}@media(prefers-color-scheme:dark){.bg{fill:#171329}text{fill:#f1dcff}}
@media(prefers-reduced-motion:no-preference){g{animation:move 8s linear infinite}
@keyframes move{from{transform:translateX(-65px)}to{transform:translateX(765px)}}
.tile{animation:eat 8s linear infinite backwards}@keyframes eat{0%{opacity:1}1%,9%{opacity:0}13%,100%{opacity:1}}}</style>
<defs><linearGradient id="bar" x2="0" y2="1"><stop stop-color="#ee91c4"/><stop offset="1" stop-color="#9568ed"/></linearGradient></defs>
<rect class="bg" width="700" height="235" rx="20"/>''']
    for i,(d,n) in enumerate(zip(days[-7:],current)):
        x = 62+96*i
        h = round(94*n/max(1,peak))
        svg.append(f'<rect x="{x-25}" y="{137-h}" width="50" height="{h}" rx="6" fill="url(#bar)"/>'
                   f'<text x="{x}" y="{128-h}">{n}</text><text x="{x}" y="163">{d:%b %d}</text>')
        for j in range(5):
            pos = x-36+j*18
            color = '#9761db' if j < round(5*n/max(peak,1)) else '#bba5df'
            delay = 8*(pos+65)/830
            svg.append(f'<rect class="tile" style="animation-delay:{delay:.2f}s" x="{pos-7}" y="195" width="14" height="14" rx="4" fill="{color}"/>')
    svg.append('<g fill="#ef82b9"><path stroke="#ef82b9" stroke-width="12" stroke-linecap="round" fill="none" d="M-55 202q12 -15 25 0t26 0"/><circle cy="202" r="10"/><circle cx="4" cy="199" r="2" fill="#351d50"/></g></svg>')
    body = f"""**{repos} original public repositories** · ⭐ Stars {stars} · {prs} public pull requests · {issues} public issues

**Top languages by public code size**  
{lang}

### 📈 My last seven days

**{total} contributions** · **{delta:+d}** versus the previous seven days · {'Busiest days' if peak and current.count(peak)>1 else 'Busiest day'} {best}

![Daily contributions {', '.join(f'{d:%b %d} ({n})' for d,n in zip(days[-7:],current))} and a pink snake crossing the calendar](assets/week.svg)

<sub>Through {days[-1]:%B %d, %Y} UTC, including today so far. The snake follows the seven daily activity blocks.</sub>"""
    path = Path('README.md')
    old = path.read_text()
    start, end = '<!-- metrics:start -->', '<!-- metrics:end -->'
    assert old.count(start) == old.count(end) == 1
    path.write_text(old.split(start)[0]+start+'\n'+body+'\n'+end+old.split(end)[1])
    Path('assets/week.svg').write_text('\n'.join(svg))

if __name__ == '__main__':
    render(*collect(datetime.now(timezone.utc).date()))
