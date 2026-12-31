-- Teams that led at half time and did not win.
-- Table name is always data.
-- Pass a plain-English note with --counted, for example:
--   --counted "matches where the team led at half-time and didn't win (draw or loss)"
WITH leads AS (
  SELECT HomeTeam AS team FROM data WHERE HTR = 'H' AND FTR <> 'H'
  UNION ALL
  SELECT AwayTeam AS team FROM data WHERE HTR = 'A' AND FTR <> 'A'
)
SELECT team, COUNT(*) AS blown_leads
FROM leads
GROUP BY team
ORDER BY blown_leads DESC, team
