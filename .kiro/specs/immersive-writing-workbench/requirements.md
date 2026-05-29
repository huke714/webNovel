# Requirements Document

## Introduction

重构小说创作应用的UI与功能架构，采用"沉浸式AI写作工作台"设计理念。目标是减少后台管理系统感，转向Notion + Cursor风格的现代工作台体验，通过极简留白、弱边框、低对比配色营造专注写作环境，同时移除低价值功能以简化产品。

## Glossary

- **Workbench**: 主工作台界面，用户进行创作活动的主要区域
- **Workspace**: 书籍工作空间，包含写作台、大纲、世界观等功能模块
- **Sidebar**: 侧边导航栏，提供快速访问工作空间各功能入口
- **Canvas**: 内容画布，占据主要视野的编辑区域
- **CommandPalette**: 命令面板，类似VS Code/Cursor的快捷命令系统
- **WritingSurface**: 写作界面，章节编辑器的核心交互区域
- **Pane**: 可折叠面板，用于展示辅助信息（诊断、伏笔等）
- **QuickAction**: 快捷操作，悬浮或侧边的一键式功能按钮

## Requirements

### Requirement 1: 工作台布局重构

**User Story:** 作为创作者，我希望工作台采用沉浸式布局，以便专注于写作内容而非管理界面。

#### Acceptance Criteria

1. THE Workbench SHALL display a minimal sidebar on the left edge instead of the current top tab navigation
2. THE Sidebar SHALL collapse to icon-only mode when the user focuses on the Canvas
3. WHEN the user hovers over the collapsed Sidebar, THE Sidebar SHALL expand to show labels
4. THE Workbench SHALL use a single-column layout with the Canvas occupying at least 70% of the viewport width
5. THE Workbench SHALL remove the sticky top bar with user info, moving it to a bottom status bar

### Requirement 2: 极简视觉设计

**User Story:** 作为创作者，我希望界面采用极简设计风格，以便减少视觉干扰。

#### Acceptance Criteria

1. THE Workbench SHALL use generous whitespace with at least 24px padding around content areas
2. THE Canvas SHALL have no visible borders, using subtle background color differences instead
3. THE Workbench SHALL use low-contrast color palette with --surface variations of 8-12% luminance difference
4. WHEN displaying cards or panels, THE Workbench SHALL use border-radius of 12px and minimal shadow
5. THE Workbench SHALL remove decorative elements like gradients and status dots unless they convey actionable information

### Requirement 3: 导航简化

**User Story:** 作为创作者，我希望导航更加简洁直观，以便快速找到所需功能。

#### Acceptance Criteria

1. THE Sidebar SHALL display only the following primary navigation items: 书架, 写作, 大纲, 世界观, 人物
2. WHEN the user clicks a book from the bookshelf, THE Workbench SHALL navigate directly to the Writing Surface for the first chapter
3. THE Sidebar SHALL provide a secondary menu for less-used functions: 叙事引擎, 伏笔, AI助手, 设置
4. WHEN the user presses Cmd/Ctrl+K, THE CommandPalette SHALL open for quick navigation and actions
5. THE Workbench SHALL remove the separate dashboard page, integrating book creation into the bookshelf view

### Requirement 4: 写作界面优化

**User Story:** 作为创作者，我希望写作界面专注且高效，以便流畅地进行创作。

#### Acceptance Criteria

1. THE WritingSurface SHALL display the chapter editor in full-width mode without side panels by default
2. WHEN the user types or generates content, THE WritingSurface SHALL hide non-essential UI elements
3. THE WritingSurface SHALL provide a floating toolbar for AI generation actions instead of inline buttons
4. WHEN the user selects text in the editor, THE WritingSurface SHALL show contextual quick actions near the selection
5. THE WritingSurface SHALL support a "Zen Mode" that hides all UI except the editor

### Requirement 5: 面板重构

**User Story:** 作为创作者，我希望辅助面板按需出现，以便在需要时获取信息而不干扰写作。

#### Acceptance Criteria

1. WHEN the user requests diagnostic information, THE Workbench SHALL open a slide-over Pane from the right edge
2. THE Pane SHALL be dismissible with a single click outside or by pressing Escape
3. WHEN the user views foreshadowing or narrative state, THE Workbench SHALL display them as collapsible sections within the Pane
4. THE Workbench SHALL remove the dedicated "foreshadowing" and "narrative" tabs, integrating them into the writing context Pane
5. WHEN the Pane is open, THE Canvas SHALL remain visible with reduced opacity overlay

### Requirement 6: 功能精简

**User Story:** 作为创作者，我希望移除低价值功能，以便界面更加清晰。

#### Acceptance Criteria

1. THE Workbench SHALL remove the admin page, moving training management to backend-only access
2. THE Workbench SHALL remove the register page, requiring invitation for new users
3. THE Workbench SHALL merge the settings page into the Sidebar secondary menu
4. THE Workbench SHALL simplify the outline page, removing the rule analytics panel
5. THE Workbench SHALL consolidate export actions into a single "Export" menu accessible from the Sidebar

### Requirement 7: 响应式与移动端

**User Story:** 作为创作者，我希望在不同设备上获得一致的体验，以便随时随地创作。

#### Acceptance Criteria

1. WHEN the viewport width is below 768px, THE Sidebar SHALL collapse to a bottom navigation bar
2. THE WritingSurface SHALL maintain readability with font-size and line-height adjustments on mobile
3. WHEN the user rotates the device to landscape, THE Workbench SHALL show the Sidebar in expanded mode
4. THE Pane SHALL take full-screen on mobile instead of slide-over
5. THE CommandPalette SHALL be accessible via a floating action button on mobile

### Requirement 8: 键盘快捷键支持

**User Story:** 作为创作者，我希望通过键盘快捷键完成常见操作，以便提高效率。

#### Acceptance Criteria

1. WHEN the user presses Cmd/Ctrl+N, THE Workbench SHALL create a new chapter
2. WHEN the user presses Cmd/Ctrl+S, THE Workbench SHALL save the current chapter
3. WHEN the user presses Cmd/Ctrl+G, THE Workbench SHALL trigger AI generation for the current chapter
4. WHEN the user presses Cmd/Ctrl+/, THE Workbench SHALL open a help modal showing all shortcuts
5. THE Workbench SHALL display shortcut hints in the CommandPalette
