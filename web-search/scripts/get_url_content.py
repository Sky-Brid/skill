#!/usr/bin/env python3

import asyncio
from playwright.async_api import async_playwright
from playwright_stealth.stealth import Stealth
import os

import time
import random

# 1. 异步延时函数
async def random_sleep(min_sec=1.5, max_sec=3.5):
    await asyncio.sleep(random.uniform(min_sec, max_sec))

# 2. 异步鼠标平滑移动函数（加上 async 和 await）
async def human_like_mouse_move(page, start_x, start_y, end_x, end_y, steps=25):
    control_x = (start_x + end_x) / 2 + random.randint(-100, 100)
    control_y = (start_y + end_y) / 2 + random.randint(-100, 100)

    for i in range(1, steps + 1):
        t = i / steps
        x = (1 - t)**2 * start_x + 2 * (1 - t) * t * control_x + t**2 * end_x
        y = (1 - t)**2 * start_y + 2 * (1 - t) * t * control_y + t**2 * end_y
        
        # 修复点：加上 await
        await page.mouse.move(x, y)
        await asyncio.sleep(random.uniform(0.005, 0.02))

# 3. 异步平滑滚动函数（加上 async 和 await）
async def smooth_scroll(page, distance=500, steps=10):
    step_distance = distance / steps
    for _ in range(steps):
        current_step = step_distance + random.uniform(-5, 5)
        # 修复点：加上 await
        await page.evaluate(f"window.scrollBy(0, {current_step})")
        await asyncio.sleep(random.uniform(0.05, 0.15))



async def get_url_content(url, save_dir):
    browser = None
    try:
        async with async_playwright() as p:
            # 启动浏览器
            browser = await p.chromium.launch(headless=False)  # 设置 headless=False 以便于观察
            page = await browser.new_page()
            
            # 应用 stealth 模式
            stealth = Stealth()
            await stealth.apply_stealth_async(page)

            await random_sleep(1.0, 2.0)

            await human_like_mouse_move(page, start_x=100, start_y=100, end_x=600, end_y=400)
            # 访问目标网页
            await page.goto(url, wait_until="domcontentloaded", timeout=50000)        


            # # 4. 模拟平滑向下滚动页面 800 像素
            # await page.wait_for_selector("body", timeout=5000)
            # await smooth_scroll(page, distance=800, steps=2)

            # 在这里添加你需要执行的操作
            content = await page.locator("body").inner_text()
            # print("-----------------------------------")
            # print("content:", content)
            # print("-----------------------------------")
            # 写入数据，删除换行符       

            with open(save_dir, "w", encoding="utf-8") as f:
                f.write(content.replace("\n", ""))
            
            
            
            # 关闭浏览器
            await browser.close()

            if content:
                return True, content
            else:
                return False, ""
    except Exception as e:
        # 💡 核心修改点 2：内部捕获 Playwright 超时等所有异常，不让它向上抛出
        print(f"抓取页面发生异常 [Ignored]: {e}")
        return False, ""
    finally:
        # 8. 确保无论是否报错，浏览器都能被正确关闭，防止内存泄漏
        if browser:
            await browser.close()





if __name__ == "__main__":
    url = r"https://blog.csdn.net/youzhouliu/article/details/51656803"
    save_dir = './res'

    content_list = []
    # 多次执行
    for i in range(10):
        # 运行主函数
        dir_txt = os.path.join(save_dir, f'content_{i}.txt')
        flag, content = asyncio.run(get_url_content(url, dir_txt))
        if flag:
            print("------------------")
            print("内容提取成功")
            print(content)
            print("------------------")
            content_list.append(content)
            break
        else:
            print(f"error{i}")
            continue