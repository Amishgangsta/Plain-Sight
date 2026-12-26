      * ============================================================
      * ORIGINAL SOFTWARE
      *
      * Creator: Randy Vickers
      * Software Architect: Randy Vickers
      * Copyright (c) 2026 Randy Vickers
      *
      * License: MIT (see the LICENSE file)
      * PlainSight is distributed under the MIT License, permitting use,
      * modification, redistribution, and commercial application, subject to
      * preservation of the original copyright and license notices.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. TEASHOP.

       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT ORDER-FILE ASSIGN TO "orders.txt"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-FILE-STATUS.

       DATA DIVISION.
       FILE SECTION.
       FD  ORDER-FILE.
       01  ORDER-RECORD.
           05  ORDER-NAME          PIC X(20).
           05  ORDER-COUNT         PIC 9(3).
           05  ORDER-PRICE         PIC 9(4)V99.

       WORKING-STORAGE SECTION.
       01  WS-FILE-STATUS          PIC XX.
       01  WS-SWITCHES.
           05  WS-END-FLAG         PIC X VALUE "N".
               88  END-OF-ORDERS         VALUE "Y".
       01  WS-TOTALS.
           05  WS-TOTAL            PIC 9(7)V99 VALUE ZERO.
           05  WS-LINE-SUM         PIC 9(7)V99.
           05  WS-ORDERS           PIC 9(5) COMP VALUE 0.
       01  WS-SIZES.
           05  WS-SIZE-NAME        PIC X(6) OCCURS 3 TIMES.
       01  WS-INDEX                PIC 9.
       01  WS-TAX-RATE             PIC V99 VALUE .19.
       01  WS-SHOWN                PIC Z,ZZZ,ZZ9.99.

       PROCEDURE DIVISION.
       MAIN-PARA.
           PERFORM OPEN-ORDERS
           PERFORM READ-ORDER
           PERFORM HANDLE-ORDER UNTIL END-OF-ORDERS
           CLOSE ORDER-FILE
           PERFORM SHOW-TOTAL
           PERFORM VARYING WS-INDEX FROM 1 BY 1 UNTIL WS-INDEX > 3
               DISPLAY "Size: " WS-SIZE-NAME(WS-INDEX)
           END-PERFORM
           STOP RUN.

       OPEN-ORDERS.
           MOVE "small" TO WS-SIZE-NAME(1)
           MOVE "medium" TO WS-SIZE-NAME(2)
           MOVE "large" TO WS-SIZE-NAME(3)
           OPEN INPUT ORDER-FILE
           IF WS-FILE-STATUS NOT = "00"
               DISPLAY "The orders could not be opened"
               STOP RUN
           END-IF.

       READ-ORDER.
           READ ORDER-FILE
               AT END
                   SET END-OF-ORDERS TO TRUE
           END-READ.

       HANDLE-ORDER.
           IF ORDER-COUNT IS NOT NUMERIC OR ORDER-NAME = SPACES
               DISPLAY "Skipped a bad order"
           ELSE
               COMPUTE WS-LINE-SUM ROUNDED =
                   ORDER-COUNT * ORDER-PRICE * (1 + WS-TAX-RATE)
                   ON SIZE ERROR
                       MOVE 0 TO WS-LINE-SUM
               END-COMPUTE
               ADD WS-LINE-SUM TO WS-TOTAL
               ADD 1 TO WS-ORDERS
               EVALUATE TRUE
                   WHEN ORDER-COUNT > 100
                       DISPLAY "A very large order"
                   WHEN ORDER-COUNT > 10
                       DISPLAY "A large order"
                   WHEN OTHER
                       CONTINUE
               END-EVALUATE
           END-IF
           PERFORM READ-ORDER.

       SHOW-TOTAL.
           MOVE WS-TOTAL TO WS-SHOWN
           DISPLAY "Orders: " WS-ORDERS
           DISPLAY "Total: " FUNCTION TRIM(WS-SHOWN)
           CALL "SAVE-TOTAL" USING BY CONTENT WS-TOTAL
               ON EXCEPTION
                   DISPLAY "The total was not saved"
           END-CALL.
