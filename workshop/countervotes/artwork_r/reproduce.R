# Recompute the paper's six tables and three figures from per-opening data.
# Run Rscript --vanilla reproduce.R [--tex]. Base R only.
options(OutDec = ".", stringsAsFactors = FALSE)
args <- commandArgs(FALSE)
script <- grep("^--file=", args, value = TRUE)
if (length(script)) setwd(dirname(normalizePath(sub("^--file=", "", script[1]))))
out <- "output"
dir.create(out, showWarnings = FALSE)
assets <- if (dir.exists("figures")) "figures" else "../figures"
nights <- c("position","uniform")
scripts <- c("original","nomination","ballot","combined")
rules <- c("N","B","P","M")
cap <- function(x) paste0(toupper(substr(x,1,1)), substring(x,2))
read_block <- function(v,n) {
  z <- read.csv(sprintf("data/v%d.csv", v), colClasses = "integer")
  stopifnot(nrow(z) == n, !anyNA(z), !anyDuplicated(z$seed),
            all(as.matrix(z[-1]) %in% 0:1))
  z
}
# Clopper-Pearson, with total two-sided error alpha.
cp <- function(k,n,alpha) {
  if (!n) return(c(0,1))
  c(if (k == 0) 0 else qbeta(alpha/2,k,n-k+1),
    if (k == n) 1 else qbeta(1-alpha/2,k+1,n-k))
}
# K counts signed tail probabilities in a family, m bounds |delta|.
signed <- function(delta,K,m=1L) {
  stopifnot(length(delta)>0, max(abs(delta))<=m)
  ci <- c(0,0)
  for (k in seq_len(m)) {
    pos <- cp(sum(delta >= k),length(delta),.05/K)
    neg <- cp(sum(delta <= -k),length(delta),.05/K)
    ci <- ci + pos - rev(neg)
  }
  100*c(mean(delta),ci)
}
# Primary Table 3 projection. The separate signed-tail sensitivity is in T6.
project <- function(delta) {
  n <- sum(delta != 0)
  d <- cp(n,length(delta),.05/4*.2)
  p <- cp(sum(delta>0),n,.05/4*.8)
  100*c(mean(delta),range(outer(d,2*p-1)))
}
# Round half away from zero as in the manuscript (1.5625 -> 1.563).
fmt <- function(x,k=3) {
  z <- sign(x)*floor(abs(x)*10^k + .5)/10^k
  sprintf("%.*f",k,ifelse(z==0,0,z))
}
ci <- function(v,k=3) {
  stopifnot(length(v)==3, v[2]<=v[1], v[1]<=v[3])
  a <- fmt(v,k)
  sprintf("$%s\\ [%s,%s]$",a[1],a[2],a[3])
}
count <- function(x) format(sum(x),big.mark=",",scientific=FALSE,trim=TRUE)
pair <- function(x) paste(sum(x>0),sum(x<0),sep=" / ")
getcol <- function(z,...) z[[paste(...,sep="_")]]
tables <- vector("list",6)
headers <- list(
 c("Opponent","N","B","M","B-N","M-N","M-B"),
 c("Night","Delta_B","Delta_P"),
 c("Night","M0","M1","M2","Gains / losses vs M0","M2-M0","Gains / losses vs M1","M2-M1"),
 c("Night","Opponent","Return","Eligible","Wins N / B / M","B-N","M-N"),
 c("Night","Script","M0","M1","Gains","Losses","M1-M0","Combined minus Ballot"),
 c("Night","Comparator","Ballot gain","Combined minus Ballot","Combined sensitivity CI"))
# T1: screened openings. The interaction is Original minus Imitation.
a <- read_block(51,2712)
diffs <- function(s) {
  w <- function(r) getcol(a,s,r)
  cbind(w("B")-w("N"),w("M")-w("N"),w("M")-w("B"))
}
for (s in c("original","always")) {
  wins <- colSums(a[paste(s,c("N","B","M"),sep="_")])
  label <- if (s=="always") "Imitation" else "Original"
  tables[[1]] <- rbind(tables[[1]],c(label,wins,apply(diffs(s),2,function(x) ci(signed(x,24)))))
}
interaction1 <- diffs("original")-diffs("always")
tables[[1]] <- rbind(tables[[1]],c("Original minus imitation","","","",
                                    apply(interaction1,2,function(x) ci(signed(x,24,2)))))
# T4: every opening in the unprotected block, including non-returns.
u <- read_block(54,8192)
for (night in c("default","position","influence")) for (s in c("original","always")) {
  w <- function(r) getcol(u,night,s,r)
  stopifnot(all(w("eligible")<=w("returned")))
  row <- c(if(s=="original") cap(night) else "",if(s=="always") "Imitation" else "Original",
           sum(w("returned")),sum(w("eligible")),
           paste(sum(w("N")),sum(w("B")),sum(w("M")),sep=" / "),
           ci(signed(w("B")-w("N"),144),2),ci(signed(w("M")-w("N"),144),2))
  tables[[4]] <- rbind(tables[[4]],row)
}
first <- read_block(59,8192)
sel <- read_block(60,16384)
fig <- NULL
record <- function(night,s,r,x) data.frame(night=night,script=s,rule=r,
                                         estimate=x[1],lower=x[2],upper=x[3])
for (night in nights) {
  h <- read_block(if(night=="position") 56 else 57,8192)
  gap <- function(s,r,t) getcol(h,s,r)-getcol(h,s,t)
  db <- gap("ballot","M","B")-gap("combined","M","B")
  dp <- gap("nomination","M","P")-gap("original","M","P")
  tables[[2]] <- rbind(tables[[2]],c(cap(night),ci(signed(db,8,2)),ci(signed(dp,8,2))))
  for (s in scripts) for (r in rules[-1]) {
    fig <- rbind(fig,record(night,s,r,signed(gap(s,r,"N"),32)))
  }
  # Regret: maximize endpoints separately, retaining the option to keep r.
  for (r in rules) {
    mx <- rep(0,3)
    for (s in scripts) for (other in setdiff(rules,r))
      mx <- pmax(mx,signed(gap(s,other,r),96))
    fig <- rbind(fig,record(night,"regret",r,mx))
  }
  vote <- function(r,s="combined") getcol(sel,night,s,r)
  d0 <- vote("M2")-vote("M0")
  d1 <- vote("M2")-vote("M1")
  tables[[3]] <- rbind(tables[[3]],c(cap(night),count(vote("M0")),count(vote("M1")),
                   count(vote("M2")),pair(d0),ci(project(d0)),pair(d1),ci(project(d1))))
  for (s in c("ballot","combined")) {
    m0 <- getcol(first,night,s,"M0")
    m1 <- getcol(first,night,s,"M1")
    delta <- m1-m0
    if (s=="ballot") ballot <- delta
    row <- c(if (s=="ballot") cap(night) else "",cap(s),count(m0),count(m1),
             sum(delta>0),sum(delta<0),ci(signed(delta,16)),
             if (s=="combined") ci(signed(delta-ballot,16,2)) else "")
    tables[[5]] <- rbind(tables[[5]],row)
  }
  for (r in c("M0","M1")) {
    b <- vote("M2","ballot")-vote(r,"ballot")
    cdelta <- vote("M2")-vote(r)
    sens <- fmt(signed(cdelta,8)[2:3])
    row <- c(if (r=="M0") cap(night) else "",if (r=="M0") "M$_0$" else "M$_1$",
             ci(signed(b,24)),ci(signed(cdelta-b,24,2)),sprintf("$[%s,%s]$",sens[1],sens[2]))
    tables[[6]] <- rbind(tables[[6]],row)
  }
}
source("render.R",local=TRUE)
