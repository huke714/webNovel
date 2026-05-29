# Implementation Plan: Immersive Writing Workbench

## Overview

This implementation plan converts the novel writing application from an admin-panel style to an immersive AI writing workbench, adopting Notion + Cursor design philosophy. The refactoring includes:

- Converting top Tab navigation to left sidebar navigation
- Canvas-first layout with 70%+ writing area
- Minimalist visual design with large whitespace and subtle colors
- On-demand panels sliding in from the right
- Streamlined functionality by removing admin/register pages and consolidating settings

## Tasks

- [x] 1. Phase 1: Layout Foundation
  - [x] 1.1 Create CSS design system variables
    - Update `globals.css` with new color palette (--bg, --surface, --surface-raised)
    - Add spacing scale CSS variables (--space-xs through --space-3xl)
    - Update border-radius variables (--radius-sm through --radius-xl)
    - Add font-family variables for workbench
    - _Requirements: 2.1, 2.2, 2.3, 2.4_

  - [x] 1.2 Create workbench layout structure
    - Create `app/(workbench)/layout.tsx` with sidebar slot and main content area
    - Create `app/(auth)/layout.tsx` for authentication pages
    - Update root `app/layout.tsx` to simplify providers
    - Add `styles/workbench.css` with layout-specific styles
    - _Requirements: 1.1, 1.4_

  - [x] 1.3 Create Sidebar component
    - Create `components/workbench/Sidebar.tsx` with navigation items
    - Create `components/workbench/SidebarItem.tsx` for individual navigation items
    - Implement collapse/expand behavior on hover
    - Add active state styling
    - _Requirements: 1.1, 1.2, 1.3, 3.1, 3.3_

  - [x] 1.4 Create StatusBar component
    - Create `components/workbench/StatusBar.tsx`
    - Display user info, current book/chapter
    - Add theme toggle to status bar
    - Add logout button
    - _Requirements: 1.5_

  - [x] 1.5 Implement responsive sidebar for mobile
    - Implement sidebar collapse to bottom navigation on mobile
    - Add bottom navigation bar component for viewports below 768px
    - Handle landscape rotation to show expanded sidebar
    - _Requirements: 7.1, 7.3_

  - [x] 1.6 Checkpoint - Layout foundation complete
    - Ensure all layout components render correctly, ask the user if questions arise.

- [x] 2. Phase 2: Core Components
  - [x] 2.1 Create CommandPalette component
    - Create `components/workbench/CommandPalette.tsx`
    - Implement command search/filter functionality
    - Add navigation commands (bookshelf, writing, outline, world, characters)
    - Add action commands (new chapter, save, generate)
    - Add keyboard shortcut hints display
    - _Requirements: 3.4, 8.5_

  - [x] 2.2 Implement global keyboard shortcuts
    - Add Cmd+K global shortcut to open CommandPalette
    - Add Cmd+N for new chapter
    - Add Cmd+S for save chapter
    - Add Cmd+G for AI generate
    - Add Cmd+/ for help modal
    - Create shortcuts help modal component
    - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5_

  - [x] 2.3 Create SlidePane component
    - Create `components/panels/SlidePane.tsx` as reusable container
    - Implement slide-in animation from right edge
    - Add backdrop overlay with click-to-close functionality
    - Implement Escape key to close
    - Support full-screen mode on mobile viewports
    - _Requirements: 5.1, 5.2, 5.4, 7.4_

  - [x] 2.4 Create DiagnosisPane component
    - Create `components/panels/DiagnosisPane.tsx`
    - Extract diagnosis logic from ChapterEditor
    - Display issues list with severity badges
    - Add fix/preview actions
    - Support selecting issue to highlight in editor
    - _Requirements: 5.1, 5.3_

  - [x] 2.5 Create ForeshadowPane component
    - Create `components/panels/ForeshadowPane.tsx`
    - Display open and resolved foreshadowings
    - Add create/edit/delete foreshadowing actions
    - Show chapter associations
    - _Requirements: 5.3, 5.4_

  - [x] 2.6 Create NarrativePane component
    - Create `components/panels/NarrativePane.tsx`
    - Display narrative state summary
    - Show character states and relationships
    - Add consistency gate status
    - _Requirements: 5.3, 5.4_

  - [x] 2.7 Create FloatingToolbar component
    - Create `components/writing/FloatingToolbar.tsx`
    - Position toolbar near selected text
    - Add AI Generate button as primary action
    - Add Polish dropdown (light/medium/deep levels)
    - Add Diagnosis button
    - Implement show/hide based on editor focus state
    - _Requirements: 4.3, 4.4_

  - [x] 2.8 Create QuickActions component
    - Create `components/writing/QuickActions.tsx`
    - Show on text selection in editor
    - Add quick formatting options
    - Add AI rewrite selected text option
    - _Requirements: 4.4_

  - [x] 2.9 Checkpoint - Core components complete
    - Ensure all core components function correctly, ask the user if questions arise.

- [x] 3. Phase 3: Page Migration
  - [x] 3.1 Create Bookshelf page
    - Create `app/(workbench)/page.tsx` as main bookshelf
    - Move book creation form to modal
    - Update BookShelfCard styling for minimal design
    - Remove dashboard hero section
    - Display books in responsive grid layout
    - _Requirements: 1.4, 2.1, 2.4, 3.5, 6.3_

  - [x] 3.2 Create Writing page (default for book)
    - Create `app/(workbench)/books/[id]/page.tsx` as writing surface
    - Integrate WritingCanvas component
    - Add horizontal chapter navigator at top
    - Wire up FloatingToolbar interaction
    - Connect DiagnosisPane via CommandPalette
    - Navigate to first or last-edited chapter on book open
    - _Requirements: 3.2, 4.1, 4.2, 4.3_

  - [x] 3.3 Refactor WritingCanvas from ChapterEditor
    - Create `components/writing/WritingCanvas.tsx` from ChapterEditor
    - Remove inline buttons from editor
    - Integrate with FloatingToolbar system
    - Add Zen Mode support (hide non-essential UI)
    - Connect to SlidePane system for auxiliary panels
    - _Requirements: 4.1, 4.2, 4.5_

  - [x] 3.4 Update ChapterNavigator component
    - Update `components/ChapterNavigator.tsx` styling
    - Make horizontal scrollable on mobile
    - Reduce visual weight with subtle styling
    - _Requirements: 4.1, 7.2_

  - [x] 3.5 Create Outline page
    - Create `app/(workbench)/books/[id]/outline/page.tsx`
    - Simplify to pure outline editor
    - Remove rule analytics panel
    - Add outline actions to top toolbar
    - _Requirements: 6.4_

  - [x] 3.6 Create World page
    - Create `app/(workbench)/books/[id]/world/page.tsx`
    - Display world-building data
    - Add AI generation button
    - Implement edit capabilities
    - _Requirements: 3.1_

  - [x] 3.7 Create Characters page
    - Create `app/(workbench)/books/[id]/characters/page.tsx`
    - Integrate CharacterGraphPanel
    - Add character sync button
    - Display character roster
    - _Requirements: 3.1_

  - [x] 3.8 Create Settings page
    - Create `app/(workbench)/books/[id]/settings/page.tsx`
    - Merge AI key configuration from old settings page
    - Add book-specific settings section
    - Add danger zone (delete book)
    - _Requirements: 6.3_

  - [x] 3.9 Checkpoint - Page migration complete
    - Ensure all pages render and navigate correctly, ask the user if questions arise.

- [x] 4. Phase 4: Polish & Integration
  - [x] 4.1 Implement Zen Mode
    - Create `components/workbench/ZenModeToggle.tsx`
    - Hide sidebar when zen mode is active
    - Hide status bar when zen mode is active
    - Increase editor font size in zen mode
    - Add Cmd+P shortcut to toggle zen mode
    - _Requirements: 4.5_

  - [x] 4.2 Implement responsive design adjustments
    - Adjust WritingCanvas padding on mobile (24px)
    - Maintain readability with font-size and line-height adjustments on mobile
    - Add floating action button for CommandPalette on mobile
    - Test on tablet and mobile viewports
    - _Requirements: 7.2, 7.5_

  - [x] 4.3 Remove deprecated pages and components
    - Remove `app/admin/` directory
    - Remove `app/register/` directory
    - Remove `app/dashboard/` directory
    - Remove `app/settings/` directory (content merged)
    - Remove unused components (AppTopBar replaced by StatusBar)
    - Update any remaining imports
    - _Requirements: 6.1, 6.2, 6.3, 6.5_

  - [x] 4.4 Create consolidated Export menu
    - Create `components/shared/ExportMenu.tsx`
    - Consolidate all export actions into single menu
    - Make accessible from Sidebar
    - _Requirements: 6.5_

  - [x] 4.5 Implement error boundaries and error handling
    - Create WorkbenchErrorBoundary component
    - Add error handling for sidebar navigation
    - Add error handling for WritingCanvas (chapter load failures, AI generation failures)
    - Add error handling for CommandPalette
    - Add error handling for SlidePane (panel content load failures)
    - Implement network error retry with exponential backoff
    - Implement auth error redirect to login

  - [x] 4.6 Final verification and testing
    - Verify all navigation paths work correctly
    - Test sidebar collapse/expand behavior
    - Test all keyboard shortcuts
    - Test mobile responsive layout
    - Verify no regressions in chapter editing
    - Verify AI generation still works
    - Test export functionality

  - [x] 4.7 Final checkpoint - All features complete
    - Ensure all tests pass, ask the user if questions arise.

## Notes

- This is a UI/UX refactoring feature with no complex business logic suitable for property-based testing
- Correctness will be verified through visual regression testing, integration tests, unit tests, and accessibility tests
- The design document's "Correctness Properties" section confirms PBT is not applicable for this UI refactoring
- No new npm packages required - uses existing Next.js 14, React, Tiptap, Tailwind CSS
- Total estimated effort: 44-60 hours across 29 sub-tasks
- Key risks: breaking existing functionality (mitigate with incremental implementation), performance impact from animations (use CSS transforms), mobile navigation usability (user testing)

## Dependencies

- No new npm packages required
- Uses existing: Next.js 14, React, Tiptap, Tailwind CSS

## Estimated Effort

| Phase | Sub-tasks | Estimated Hours |
|-------|-----------|-----------------|
| Phase 1: Layout Foundation | 6 tasks | 8-12 hours |
| Phase 2: Core Components | 9 tasks | 12-16 hours |
| Phase 3: Page Migration | 9 tasks | 16-20 hours |
| Phase 4: Polish & Integration | 7 tasks | 8-12 hours |
| **Total** | **31 sub-tasks** | **44-60 hours** |

## Risk Assessment

| Risk | Mitigation |
|------|------------|
| Breaking existing functionality | Implement incrementally, test each phase |
| Performance impact from animations | Use CSS transforms, test on low-end devices |
| Mobile navigation usability | User test bottom navigation pattern |
| Keyboard shortcut conflicts | Check against browser shortcuts, make customizable |

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "1.2"] },
    { "id": 1, "tasks": ["1.3", "1.4", "1.5"] },
    { "id": 2, "tasks": ["1.6", "2.1", "2.2", "2.3"] },
    { "id": 3, "tasks": ["2.4", "2.5", "2.6", "2.7", "2.8"] },
    { "id": 4, "tasks": ["2.9", "3.1", "3.3", "3.4"] },
    { "id": 5, "tasks": ["3.2", "3.5", "3.6", "3.7", "3.8"] },
    { "id": 6, "tasks": ["3.9", "4.1", "4.2", "4.4"] },
    { "id": 7, "tasks": ["4.3", "4.5", "4.6", "4.7"] }
  ]
}
```
