ANIMEX_BASE = "https://animex.one"
GRAPHQL_URL = "https://graphql.animex.one/graphql"
REST_URL = "https://pp.animex.one/rest/api"

REQUEST_HEADERS = {"Referer": ANIMEX_BASE + "/"}

# The site's own catalogue search, trimmed to the fields nviu uses.
SEARCH_QUERY = (
    "query FastSearch($query: String, $limit: Int, $includeAdult: Boolean) { "
    "catalogAnime(filter: { query: $query, includeAdult: $includeAdult }, "
    "limit: $limit) { items { id anilistId malId titleRomaji titleEnglish "
    "format episodeCount } } }"
)
