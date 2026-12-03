players <- read.csv(
  "data/atp_players.csv",
  stringsAsFactors = FALSE
)

players$player_name <- trimws(
  paste(players$name_first, players$name_last)
)

head(players[c("name_first", "name_last", "player_name")])

players$birth_date <- as.Date(
  as.character(players$dob),
  format = "%Y%m%d"
)

head(players[c("dob", "birth_date")])

players$height_cm <- players$height

players$height_cm[
  !is.na(players$height_cm) & players$height_cm <= 0
] <- NA


players_clean <- players[c(
  "player_id",
  "player_name",
  "birth_date",
  "hand",
  "height_cm"
)]

head(players_clean)


matches_2024 <- read.csv(
  "data/atp_matches_2024.csv"
)

slams_2024 <- subset(matches_2024, tourney_level == "G")

slam_player_ids <- unique(c(
  slams_2024$winner_id,
  slams_2024$loser_id
))

players_2024 <- subset(players_clean, player_id %in% slam_player_ids)

nrow(slams_2024)
nrow(players_2024)



write.csv(
  players_2024,
  "data/players_2024.csv",
  row.names = FALSE,
  na = ""
)
# Next, prepare the four rows for grand_slams. 
# The match file repeats the tournament details on every match row, 
# so we’ll select those details and keep just one copy of each edition.

grand_slams_2024 <- unique(slams_2024[c(
  "tourney_id",
  "tourney_name",
  "surface",
  "tourney_date"
)])

names(grand_slams_2024) <- c(
  "tournament_id", "tournament_name", "surface", "start_date"
)

grand_slams_2024$start_date <- as.Date(
  as.character(grand_slams_2024$start_date),
  format = "%Y%m%d"
)

grand_slams_2024


write.csv(
  grand_slams_2024,
  "data/grand_slams_2024.csv",
  row.names = FALSE,
  na = ""
)

# Next, prepare the 508 rows for matches. 
# The source’s match_num can repeat across tournaments, 
# so combine it with tourney_id to create a unique match_id. 
# We’ll use that same ID when we load match_players

matches_to_load <- data.frame(
  match_id = paste(slams_2024$tourney_id, slams_2024$match_num, sep = "-"),
  tournament_id = slams_2024$tourney_id,
  round = slams_2024$round,
  score = slams_2024$score
)

head(matches_to_load)
nrow(matches_to_load)
anyDuplicated(matches_to_load$match_id)

write.csv(
  matches_to_load,
  "data/matches_to_load_2024.csv",
  row.names = FALSE,
  na = ""
)

# Next, prepare match_players, the last table. 
# Each match becomes two rows: one for the winner (TRUE) and one for the loser (FALSE). 
# Both rows reuse the same match_id from matches_to_load
winners <- data.frame(
  match_id = matches_to_load$match_id,
  player_id = slams_2024$winner_id,
  pre_match_ranking = slams_2024$winner_rank,
  age = slams_2024$winner_age,
  won = TRUE
)

losers <- data.frame(
  match_id = matches_to_load$match_id,
  player_id = slams_2024$loser_id,
  pre_match_ranking = slams_2024$loser_rank,
  age = slams_2024$loser_age,
  won = FALSE
)

match_players_2024 <- rbind(winners, losers)

nrow(match_players_2024)
table(match_players_2024$won)
anyDuplicated(match_players_2024[c("match_id", "player_id")])

write.csv(
  match_players_2024,
  "data/match_players_2024.csv",
  row.names = FALSE,
  na = ""
)
