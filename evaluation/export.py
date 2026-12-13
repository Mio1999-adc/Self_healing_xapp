"""Small table exports; data and headers must be supplied by the caller."""
import csv
import io
from .measurement import atomic_summary


def table_text(rows,columns,format='markdown'):
    if not columns or len(set(columns))!=len(columns):raise ValueError('Unique columns required')
    def cell(value):return 'N/A' if value is None else str(value)
    if format=='csv':
        buf=io.StringIO(newline='');writer=csv.writer(buf);writer.writerow(columns)
        for row in rows:writer.writerow([cell(row.get(c)) for c in columns])
        return buf.getvalue()
    if format=='markdown':
        def esc(x):return cell(x).replace('|','\\|').replace('\n',' ')
        return '| '+' | '.join(map(esc,columns))+' |\n| '+' | '.join(['---']*len(columns))+' |\n'+''.join('| '+' | '.join(esc(r.get(c)) for c in columns)+' |\n' for r in rows)
    if format=='latex':
        def esc(x):
            text=cell(x)
            for a,b in [('\\',r'\textbackslash{}'),('&',r'\&'),('%',r'\%'),('_',r'\_'),('#',r'\#')]:text=text.replace(a,b)
            return text
        return '\\begin{tabular}{'+'l'*len(columns)+'}\n'+' & '.join(map(esc,columns))+' \\\\\n'+''.join(' & '.join(esc(r.get(c)) for c in columns)+' \\\\\n' for r in rows)+'\\end{tabular}\n'
    raise ValueError('Unsupported format')
