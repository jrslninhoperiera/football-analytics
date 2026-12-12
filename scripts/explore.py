import pandas as pd

df = pd.read_csv(r'ucl_matches_2019_2026.csv')
print(df.shape)
print('season counts:'); print(df.season.value_counts().sort_index())
print('stages:'); print(df.stage.value_counts())
teams = pd.concat([df.home_team, df.away_team]).unique()
print('teams:', len(teams))
print(sorted(teams))
print('date range:', df.date.min(), df.date.max())
print('missing stats rows:', int(df.possession_home.isna().sum()))
print('neutral venues:', int((df.venue=='neutral').sum()))
print('unique venues:', int(df.venue.nunique()))
print('goals per match:', round(float((df.score_home+df.score_away).mean()),3))
print('home win %:', round(float((df.score_home>df.score_away).mean())*100,1),
      'draw', round(float((df.score_home==df.score_away).mean())*100,1),
      'away', round(float((df.score_home<df.score_away).mean())*100,1))
print(df[df.possession_home.isna()][['season','date','home_team','away_team']].to_string())
print('bad names:', [t for t in teams if t != t.strip() or '  ' in t])
print('dup matches:', df.duplicated(subset=['season','date','home_team','away_team']).sum())
print('httotal>ft rows:', int(((df.ht_score_home+df.ht_score_away) > (df.score_home+df.score_away)).sum()))
print('sot>shots rows:', int(((df.shots_on_target_home>df.shots_home)|(df.shots_on_target_away>df.shots_away)).sum()))
