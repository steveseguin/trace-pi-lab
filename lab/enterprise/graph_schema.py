GRAPH_SCHEMA = """
create table if not exists graph_builds(graph text primary key, stats text);
create table if not exists graph_files(id integer primary key,graph text,path text,repo text,package text,unique(graph,path));
create index if not exists graph_group on graph_files(graph,repo,package);
create table if not exists operations(id integer primary key,file int,span int,line int,unique(file,span));
create index if not exists graph_line on operations(file,line);
create table if not exists links(src int,dst int,at int,kind text,binding text,question text,external int,
  primary key(src,dst,at,kind,binding)) without rowid;
create index if not exists backwards on links(dst);
create table if not exists observations(seq integer primary key,graph text,node int,author text,origin text,
    line int,statement text,question text,unique(graph,node,line,statement,question));
create index if not exists past on observations(graph,node,seq);
create table if not exists withdrawals(note integer primary key, graph text, stamp integer unique, reason text);
create index if not exists withdrawn on withdrawals(graph,stamp);
"""
