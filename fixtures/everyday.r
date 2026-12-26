# ============================================================
# ORIGINAL SOFTWARE
#
# Creator: Randy Vickers
# Software Architect: Randy Vickers
# Copyright (c) 2026 Randy Vickers
#
# License: MIT (see the LICENSE file)
# PlainSight is distributed under the MIT License, permitting use,
# modification, redistribution, and commercial application, subject to
# preservation of the original copyright and license notices.
# ============================================================
# A small shop: what is on the shelves, what is sold and what has to be ordered again.
library(dplyr)
library(R6)

tax_rate <- 0.25
low_stock <- 5L
shop_file <- "stock.csv"

#' A basket holds what one customer wants to buy.
Basket <- R6Class("Basket",
  public = list(
    items = NULL,
    total = 0,
    initialize = function() {
      self$items <- character()
    },
    add = function(name, price) {
      self$items <- c(self$items, name)
      self$total <- self$total + price
      invisible(self)
    }
  )
)

#' Read the stock list, or start an empty one.
load_stock <- function(path) {
  if (!file.exists(path)) {
    message("No stock file yet: ", path)
    return(data.frame(name = character(), price = numeric(), count = integer()))
  }
  read.csv(path)
}

#' The price with tax added.
with_tax <- function(price, rate = tax_rate) {
  round(price * (1 + rate), 2)
}

sell <- function(stock, name, amount = 1) {
  if (!name %in% stock$name) {
    stop("We do not sell ", name)
  }
  row <- which(stock$name == name)
  if (stock$count[row] < amount) {
    warning("Not enough in stock")
    return(stock)
  }
  stock$count[row] <- stock$count[row] - amount
  stock
}

to_order <- function(stock) {
  stock |>
    filter(count < low_stock) |>
    arrange(count) |>
    select(name, count)
}

describe_level <- function(count) {
  switch(as.character(min(count, 2)),
    "0" = "sold out",
    "1" = "almost gone",
    "plenty"
  )
}

save_stock <- function(stock, path) {
  result <- tryCatch({
    write.csv(stock, path)
    TRUE
  }, error = function(e) {
    message("Could not save: ", conditionMessage(e))
    FALSE
  })
  result
}

main <- function() {
  stock <- load_stock(shop_file)
  if (nrow(stock) == 0) {
    stock <- data.frame(name = c("tea", "jam"), price = c(3, 4.5), count = c(10, 2))
  }
  basket <- Basket$new()
  wanted <- c("tea", "jam", "soap")
  for (name in wanted) {
    if (!name %in% stock$name) {
      next
    }
    stock <- sell(stock, name)
    price <- with_tax(stock$price[stock$name == name])
    basket$add(name, price)
  }
  labels <- sapply(stock$count, function(n) describe_level(n))
  print(labels)
  cat("Total:", basket$total, "\n")
  print(to_order(stock))
  save_stock(stock, shop_file)
}

main()
