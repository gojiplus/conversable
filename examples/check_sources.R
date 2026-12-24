library(checkmate)
source("../tubern/R/list_group_items.R")
source("../tubern/R/validation_helpers.R")
source("../../themains/virustotal/R/get_analysis.R")
tubern_GET <- function(path, query) list(path, query)
vt_get <- function(path) path
tubern_abort <- function(message, ...) stop(message)
stopifnot(
  identical(list_group_items("grp/0005"), list("groupItems", c(groupId = "grp/0005"))),
  identical(get_analysis("demo-002"), "analyses/demo-002"),
  inherits(try(get_analysis(123), silent = TRUE), "try-error"),
  inherits(try(.validate_dates("2024-02-29", "2024-02-01"), silent = TRUE), "try-error")
)
print(.validate_dates("2024-02-01", "2024-02-29"))
