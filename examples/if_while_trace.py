from pyworld import title, wait

n = 1
while n <= 4:
    if n % 2 == 0:
        title(f"偶数: {n}")
        wait(2.5)
    else:
        title(f"奇数: {n}")
        wait(2.5)
    n += 1

title("おわり")
