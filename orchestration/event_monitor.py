"""Read events without introducing a persistent background service."""
from datetime import datetime, timezone
import json

def collect(client, output, since, until):
    with open(output, 'a', encoding='utf-8') as stream:
        for event in client.events(since=since, until=until, decode=True, filters={'type':'service'}):
            if event.get('Actor',{}).get('Attributes',{}).get('name','').startswith('ricresearch_'):
                record={'observed_at': datetime.now(timezone.utc).isoformat(), 'source':'docker', 'event':event}
                stream.write(json.dumps(record)+'\n')
