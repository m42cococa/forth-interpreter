\ Fibonacci sequence in Forth
: FIB  ( n -- fib )
    DUP 1 <= IF
    ELSE
        DUP  1- RECURSE
        SWAP 2- RECURSE
        +
    THEN
;

: FIBS  ( n -- )
    ." Fibonacci sequence:" CR
    0 DO
        I FIB .
    LOOP
    CR
;

15 FIBS
