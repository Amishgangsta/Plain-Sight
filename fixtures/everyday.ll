; ============================================================
; ORIGINAL SOFTWARE
;
; Creator: Randy Vickers
; Software Architect: Randy Vickers
; Copyright (c) 2026 Randy Vickers
;
; License: MIT (see the LICENSE file)
; PlainSight is distributed under the MIT License, permitting use,
; modification, redistribution, and commercial application, subject to
; preservation of the original copyright and license notices.
; ============================================================
; A small shop: it keeps a few goods, adds up what is in stock and prints a report.
; RUN: opt -S %s | FileCheck %s
; CHECK: define i32 @main

source_filename = "shop.c"
target datalayout = "e-m:e-p270:32:32-i64:64-n8:16:32:64-S128"
target triple = "x86_64-pc-linux-gnu"

%struct.item = type { ptr, i32, double }

@.name = private unnamed_addr constant [4 x i8] c"Tea\00", align 1
@.report = private unnamed_addr constant [15 x i8] c"%d in stock %f\00", align 1
@.empty = private unnamed_addr constant [15 x i8] c"Nothing to do.\00", align 1
@total = internal global i32 0, align 4
@prices = constant [3 x double] [double 2.500000e+00, double 4.000000e+00, double 1.250000e+00], align 16

declare i32 @printf(ptr noundef, ...)
declare i32 @puts(ptr noundef)
declare ptr @malloc(i64 noundef)
declare void @free(ptr noundef)
declare void @llvm.lifetime.start.p0(i64, ptr)

; Puts one more item on the shelf.
define internal ptr @make_item(ptr noundef %name, i32 noundef %count) #0 {
entry:
  %item = call ptr @malloc(i64 noundef 24)
  store ptr %name, ptr %item, align 8
  %count.addr = getelementptr inbounds %struct.item, ptr %item, i32 0, i32 1
  store i32 %count, ptr %count.addr, align 8
  ret ptr %item
}

define i32 @stock_value(ptr noundef %items, i32 noundef %n) #0 {
entry:
  %any = icmp sgt i32 %n, 0
  br i1 %any, label %loop, label %done

loop:                                             ; preds = %entry, %loop
  %i = phi i32 [ 0, %entry ], [ %next, %loop ]
  %sum = phi i32 [ 0, %entry ], [ %new.sum, %loop ]
  %slot = getelementptr inbounds %struct.item, ptr %items, i32 %i, i32 1
  %count = load i32, ptr %slot, align 4
  %new.sum = add nsw i32 %sum, %count
  %next = add nuw nsw i32 %i, 1
  %more = icmp slt i32 %next, %n
  br i1 %more, label %loop, label %done

done:
  %result = phi i32 [ 0, %entry ], [ %new.sum, %loop ]
  store i32 %result, ptr @total, align 4
  ret i32 %result
}

define double @price_of(i32 %kind) {
entry:
  switch i32 %kind, label %unknown [
    i32 0, label %known
    i32 1, label %known
  ]

known:
  %wide = sext i32 %kind to i64
  %place = getelementptr inbounds [3 x double], ptr @prices, i64 0, i64 %wide
  %price = load double, ptr %place, align 8
  %more = fmul double %price, 1.190000e+00
  ret double %more

unknown:
  ret double 0.000000e+00
}

define i32 @main() #0 {
entry:
  %room = alloca [2 x %struct.item], align 16
  call void @llvm.lifetime.start.p0(i64 48, ptr %room)
  %item = call ptr @make_item(ptr noundef @.name, i32 noundef 7)
  %value = call i32 @stock_value(ptr noundef %item, i32 noundef 1)
  %price = call double @price_of(i32 1)
  %empty = icmp eq i32 %value, 0
  br i1 %empty, label %nothing, label %report

nothing:
  %a = call i32 @puts(ptr noundef @.empty)
  br label %end

report:
  %b = call i32 (ptr, ...) @printf(ptr noundef @.report, i32 noundef %value, double noundef %price)
  br label %end

end:
  %code = select i1 %empty, i32 1, i32 0
  call void @free(ptr noundef %item)
  ret i32 %code
}

attributes #0 = { noinline nounwind "frame-pointer"="all" }

!llvm.module.flags = !{!0}
!llvm.ident = !{!1}
!0 = !{i32 1, !"wchar_size", i32 4}
!1 = !{!"clang version 18.1.3"}
