"""
Discord UI 뷰 클래스들
- 재사용 가능한 Discord UI 컴포넌트
- 모달, 뷰, 버튼 등의 UI 요소들
"""

import discord
from discord.ext import commands
import asyncio
from typing import Optional, List, Callable


class ConfirmView(discord.ui.View):
    """확인/취소 버튼 뷰"""
    
    def __init__(self, *, timeout: float = 180.0):
        super().__init__(timeout=timeout)
        self.value: Optional[bool] = None

    @discord.ui.button(label='확인', style=discord.ButtonStyle.green)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.value = True
        self.stop()

    @discord.ui.button(label='취소', style=discord.ButtonStyle.grey)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.value = False
        self.stop()


class PaginatorView(discord.ui.View):
    """페이지네이션 뷰"""
    
    def __init__(self, pages: List[discord.Embed], *, timeout: float = 300.0):
        super().__init__(timeout=timeout)
        self.pages = pages
        self.current_page = 0
        
        # 페이지가 1개면 버튼 비활성화
        if len(pages) <= 1:
            for item in self.children:
                item.disabled = True

    @discord.ui.button(label='◀️', style=discord.ButtonStyle.grey)
    async def previous_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.current_page > 0:
            self.current_page -= 1
            await interaction.response.edit_message(embed=self.pages[self.current_page], view=self)
        else:
            await interaction.response.defer()

    @discord.ui.button(label='▶️', style=discord.ButtonStyle.grey)
    async def next_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.current_page < len(self.pages) - 1:
            self.current_page += 1
            await interaction.response.edit_message(embed=self.pages[self.current_page], view=self)
        else:
            await interaction.response.defer()

    @discord.ui.button(label='🏠', style=discord.ButtonStyle.green)
    async def first_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.current_page != 0:
            self.current_page = 0
            await interaction.response.edit_message(embed=self.pages[self.current_page], view=self)
        else:
            await interaction.response.defer()

    @discord.ui.button(label='🔚', style=discord.ButtonStyle.red)
    async def last_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.current_page != len(self.pages) - 1:
            self.current_page = len(self.pages) - 1
            await interaction.response.edit_message(embed=self.pages[self.current_page], view=self)
        else:
            await interaction.response.defer()


class NumberInputModal(discord.ui.Modal):
    """숫자 입력 모달"""
    
    def __init__(self, title: str, label: str, placeholder: str = "", min_value: int = 1, max_value: int = 999999):
        super().__init__(title=title)
        self.min_value = min_value
        self.max_value = max_value
        self.value: Optional[int] = None
        
        self.number_input = discord.ui.TextInput(
            label=label,
            placeholder=placeholder,
            style=discord.TextStyle.short,
            required=True
        )
        self.add_item(self.number_input)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            value = int(self.number_input.value)
            if self.min_value <= value <= self.max_value:
                self.value = value
                await interaction.response.defer()
            else:
                await interaction.response.send_message(
                    f"❌ {self.min_value} ~ {self.max_value} 사이의 값을 입력하세요",
                    ephemeral=True
                )
        except ValueError:
            await interaction.response.send_message(
                "❌ 올바른 숫자를 입력하세요",
                ephemeral=True
            )


class TextInputModal(discord.ui.Modal):
    """텍스트 입력 모달"""
    
    def __init__(self, title: str, label: str, placeholder: str = "", max_length: int = 1024):
        super().__init__(title=title)
        self.value: Optional[str] = None
        
        self.text_input = discord.ui.TextInput(
            label=label,
            placeholder=placeholder,
            style=discord.TextStyle.paragraph if max_length > 100 else discord.TextStyle.short,
            max_length=max_length,
            required=True
        )
        self.add_item(self.text_input)

    async def on_submit(self, interaction: discord.Interaction):
        self.value = self.text_input.value
        await interaction.response.defer()


class SelectMenuView(discord.ui.View):
    """선택 메뉴 뷰"""
    
    def __init__(self, options: List[discord.SelectOption], *, placeholder: str = "선택하세요", timeout: float = 180.0):
        super().__init__(timeout=timeout)
        self.value: Optional[str] = None
        
        self.select_menu = discord.ui.Select(
            placeholder=placeholder,
            options=options,
            max_values=1
        )
        self.select_menu.callback = self.select_callback
        self.add_item(self.select_menu)

    async def select_callback(self, interaction: discord.Interaction):
        self.value = self.select_menu.values[0]
        await interaction.response.defer()
        self.stop()


class MultiSelectView(discord.ui.View):
    """다중 선택 메뉴 뷰"""
    
    def __init__(self, options: List[discord.SelectOption], *, placeholder: str = "선택하세요 (여러 개 가능)", 
                 min_values: int = 1, max_values: int = None, timeout: float = 180.0):
        super().__init__(timeout=timeout)
        self.values: List[str] = []
        
        if max_values is None:
            max_values = min(len(options), 25)  # Discord 제한
        
        self.select_menu = discord.ui.Select(
            placeholder=placeholder,
            options=options,
            min_values=min_values,
            max_values=max_values
        )
        self.select_menu.callback = self.select_callback
        self.add_item(self.select_menu)
        
        # 확인 버튼 추가
        self.confirm_button = discord.ui.Button(label="확인", style=discord.ButtonStyle.green)
        self.confirm_button.callback = self.confirm_callback
        self.add_item(self.confirm_button)

    async def select_callback(self, interaction: discord.Interaction):
        self.values = self.select_menu.values
        await interaction.response.send_message(
            f"✅ {len(self.values)}개 항목을 선택했습니다. '확인' 버튼을 눌러 완료하세요.",
            ephemeral=True
        )

    async def confirm_callback(self, interaction: discord.Interaction):
        await interaction.response.defer()
        self.stop()


class YesNoView(discord.ui.View):
    """예/아니오 선택 뷰"""
    
    def __init__(self, *, timeout: float = 180.0):
        super().__init__(timeout=timeout)
        self.value: Optional[bool] = None

    @discord.ui.button(label='예', style=discord.ButtonStyle.green, emoji='✅')
    async def yes(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.value = True
        await interaction.response.defer()
        self.stop()

    @discord.ui.button(label='아니오', style=discord.ButtonStyle.red, emoji='❌')
    async def no(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.value = False
        await interaction.response.defer()
        self.stop()


class TimedView(discord.ui.View):
    """시간 제한이 있는 기본 뷰"""
    
    def __init__(self, *, timeout: float = 180.0, auto_disable: bool = True):
        super().__init__(timeout=timeout)
        self.auto_disable = auto_disable
        self.message: Optional[discord.Message] = None

    async def on_timeout(self):
        """타임아웃 시 버튼 비활성화"""
        if self.auto_disable and self.message:
            for item in self.children:
                item.disabled = True
            
            try:
                await self.message.edit(view=self)
            except discord.NotFound:
                pass  # 메시지가 삭제됨

    def set_message(self, message: discord.Message):
        """메시지 설정 (타임아웃 시 수정을 위해)"""
        self.message = message


class LoadingView(discord.ui.View):
    """로딩 표시용 뷰"""
    
    def __init__(self):
        super().__init__(timeout=None)
        
        button = discord.ui.Button(
            label="처리 중...",
            style=discord.ButtonStyle.secondary,
            emoji="⏳",
            disabled=True
        )
        self.add_item(button)


# ==================== 유틸리티 함수들 ====================

async def get_user_confirmation(interaction: discord.Interaction, message: str, *, timeout: float = 180.0) -> Optional[bool]:
    """사용자 확인을 받는 헬퍼 함수"""
    embed = discord.Embed(
        title="확인 요청",
        description=message,
        color=discord.Color.yellow()
    )
    
    view = ConfirmView(timeout=timeout)
    await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
    
    await view.wait()
    return view.value


async def get_user_input_number(interaction: discord.Interaction, title: str, label: str, 
                               min_value: int = 1, max_value: int = 999999) -> Optional[int]:
    """사용자에게서 숫자를 입력받는 헬퍼 함수"""
    modal = NumberInputModal(title, label, min_value=min_value, max_value=max_value)
    await interaction.response.send_modal(modal)
    
    await modal.wait()
    return modal.value


async def get_user_input_text(interaction: discord.Interaction, title: str, label: str, 
                             max_length: int = 1024) -> Optional[str]:
    """사용자에게서 텍스트를 입력받는 헬퍼 함수"""
    modal = TextInputModal(title, label, max_length=max_length)
    await interaction.response.send_modal(modal)
    
    await modal.wait()
    return modal.value


async def paginate_embeds(interaction: discord.Interaction, embeds: List[discord.Embed], *, ephemeral: bool = False):
    """임베드 목록을 페이지네이션으로 표시"""
    if not embeds:
        await interaction.response.send_message("❌ 표시할 내용이 없습니다", ephemeral=ephemeral)
        return
    
    if len(embeds) == 1:
        await interaction.response.send_message(embed=embeds[0], ephemeral=ephemeral)
        return
    
    view = PaginatorView(embeds)
    
    # 첫 번째 페이지에 페이지 정보 추가
    embeds[0].set_footer(text=f"페이지 1/{len(embeds)} | 다음 페이지: ▶️")
    
    await interaction.response.send_message(embed=embeds[0], view=view, ephemeral=ephemeral)
    view.set_message(await interaction.original_response())


def create_embed_pages(items: List, items_per_page: int = 10, 
                      title_format: str = "목록", 
                      item_format: Callable[[int, any], str] = lambda i, item: f"{i}. {item}",
                      color: discord.Color = discord.Color.blue()) -> List[discord.Embed]:
    """아이템 목록을 페이지별 임베드로 변환"""
    embeds = []
    
    for page_num in range(0, len(items), items_per_page):
        page_items = items[page_num:page_num + items_per_page]
        
        embed = discord.Embed(
            title=f"{title_format} - {page_num // items_per_page + 1}페이지",
            color=color
        )
        
        description_lines = []
        for i, item in enumerate(page_items, start=page_num + 1):
            formatted_item = item_format(i, item)
            description_lines.append(formatted_item)
        
        embed.description = "\n".join(description_lines)
        embed.set_footer(text=f"총 {len(items)}개 항목")
        
        embeds.append(embed)
    
    return embeds