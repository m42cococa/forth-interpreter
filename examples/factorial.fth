\ Factorial in Forth
: FACTORIAL  ( n -- n! )
    DUP 1 <= IF
        DROP 1
    ELSE
        DUP 1- RECURSE *
    THEN
;

." 5! = " 5 FACTORIAL . CR
." 10! = " 10 FACTORIAL . CR
." 12! = " 12 FACTORIAL . CR
