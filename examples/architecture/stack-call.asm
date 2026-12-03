; AC-8v2 / AC-16v1 shared teaching program
LDI R0, 5
LDI R1, 3
CALL add_numbers
PUSH R0
LDI R0, 0
POP R2
STORE R2, 10
LOAD R3, 10
HALT
add_numbers:
ADD R0, R1
RET
