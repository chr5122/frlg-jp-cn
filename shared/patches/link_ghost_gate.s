.syntax unified
.cpu arm7tdmi
.thumb
.text
.balign 4
.global ghost_allowed
.thumb_func
ghost_allowed:
 ldr r1,=0x02022AAC
 ldr r1,[r1]
 ldr r2,=0x8000
 tst r1,r2
 beq allowed
 movs r2,#2
 tst r1,r2
 bne denied
 ldr r2,=0x2000
 tst r1,r2
 bne allowed
 ldr r1,=0x020241E4
 movs r2,#6
1:
 cmp r0,r1
 beq allowed
 adds r1,#100
 subs r2,#1
 bne 1b
denied:
 movs r0,#0
 bx lr
allowed:
 movs r0,#1
 bx lr
.ltorg
