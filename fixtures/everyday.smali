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
.class public Lcom/example/shop/Till;
.super Ljava/lang/Object;
.source "Till.java"


# static fields
.field private static final TAG:Ljava/lang/String; = "Till"


# instance fields
.field private total:I


# direct methods
.method public constructor <init>()V
    .registers 2

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    const/4 v0, 0x0

    iput v0, p0, Lcom/example/shop/Till;->total:I

    return-void
.end method

.method public static main([Ljava/lang/String;)V
    .registers 4

    new-instance v0, Lcom/example/shop/Till;

    invoke-direct {v0}, Lcom/example/shop/Till;-><init>()V

    const/4 v1, 0x3

    new-array v1, v1, [I

    fill-array-data v1, :array_0

    invoke-virtual {v0, v1}, Lcom/example/shop/Till;->addAll([I)I

    move-result v2

    invoke-static {v2}, Lcom/example/shop/Till;->sizeName(I)Ljava/lang/String;

    move-result-object v2

    sget-object v3, Ljava/lang/System;->out:Ljava/io/PrintStream;

    invoke-virtual {v3, v2}, Ljava/io/PrintStream;->println(Ljava/lang/String;)V

    return-void

    :array_0
    .array-data 4
        0x2
        0x5
        0x9
    .end array-data
.end method

.method public static sizeName(I)Ljava/lang/String;
    .registers 2
    .param p0, "amount"    # I

    packed-switch p0, :pswitch_data_0

    const-string v0, "large"

    return-object v0

    :pswitch_0
    const-string v0, "nothing"

    return-object v0

    :pswitch_1
    const-string v0, "small"

    return-object v0

    :pswitch_data_0
    .packed-switch 0x0
        :pswitch_0
        :pswitch_1
    .end packed-switch
.end method


# virtual methods
.method public addAll([I)I
    .registers 6
    .param p1, "prices"    # [I

    const/4 v0, 0x0

    :goto_0
    array-length v1, p1

    if-ge v0, v1, :cond_0

    aget v2, p1, v0

    if-lez v2, :cond_1

    iget v3, p0, Lcom/example/shop/Till;->total:I

    add-int/2addr v3, v2

    iput v3, p0, Lcom/example/shop/Till;->total:I

    :cond_1
    add-int/lit8 v0, v0, 0x1

    goto :goto_0

    :cond_0
    iget v0, p0, Lcom/example/shop/Till;->total:I

    return v0
.end method

.method public read(Ljava/lang/String;)I
    .registers 4
    .param p1, "text"    # Ljava/lang/String;

    :try_start_0
    invoke-static {p1}, Ljava/lang/Integer;->parseInt(Ljava/lang/String;)I

    move-result v0
    :try_end_0
    .catch Ljava/lang/NumberFormatException; {:try_start_0 .. :try_end_0} :catch_0

    return v0

    :catch_0
    move-exception v0

    const-string v1, "Till"

    const-string v0, "not a number"

    invoke-static {v1, v0}, Landroid/util/Log;->e(Ljava/lang/String;Ljava/lang/String;)I

    const/4 v0, -0x1

    return v0
.end method
