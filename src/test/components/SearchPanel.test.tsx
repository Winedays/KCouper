import { describe, it, expect, vi, beforeEach, beforeAll } from "vitest";
import { render } from "@testing-library/react";
import { screen, fireEvent } from "@testing-library/dom";
import SearchPanel from "@/components/SearchPanel";
import { itemFilters, type ItemFilterId } from "@/components/ItemFilter";
import type { SortOption, SecondarySortOption } from "@/components/SortSelect";
import type { ActiveFiltersMap } from "@/hooks/useCouponFilters";

describe("SearchPanel", () => {
  const defaultProps = {
    searchQuery: "",
    onSearchChange: vi.fn(),
    searchAllOptions: false,
    onSearchAllOptionsChange: vi.fn(),
    activeFilters: {} as ActiveFiltersMap,
    excludeFilters: new Set<ItemFilterId>(),
    onFilterToggle: vi.fn(),
    onFilterCountChange: vi.fn(),
    onClearAll: vi.fn(),
    showFavoritesOnly: false,
    onToggleFavorites: vi.fn(),
    favoritesCount: 0,
    primarySort: "price-asc" as SortOption,
    onPrimarySortChange: vi.fn(),
    secondarySort: "discount-desc" as SecondarySortOption,
    onSecondarySortChange: vi.fn(),
    sortBy: "price-asc" as SortOption,
    onSortChange: vi.fn(),
    resultCount: 100,
    priceRange: null as [number, number] | null,
    onPriceRangeChange: vi.fn(),
    priceStats: { min: 0, max: 500 },
  };

  beforeEach(() => {
    vi.clearAllMocks();
  });

  describe("搜尋輸入框", () => {
    it("應該渲染搜尋輸入框", () => {
      render(<SearchPanel {...defaultProps} />);
      expect(screen.getByPlaceholderText("搜尋優惠券或食品名稱...")).toBeInTheDocument();
    });

    it("應該顯示搜尋內容", () => {
      render(<SearchPanel {...defaultProps} searchQuery="炸雞" />);
      const input = screen.getByPlaceholderText("搜尋優惠券或食品名稱...") as HTMLInputElement;
      expect(input.value).toBe("炸雞");
    });

    it("輸入文字應該呼叫 onSearchChange", () => {
      const onSearchChange = vi.fn();
      render(<SearchPanel {...defaultProps} onSearchChange={onSearchChange} />);
      
      const input = screen.getByPlaceholderText("搜尋優惠券或食品名稱...");
      fireEvent.change(input, { target: { value: "蛋撻" } });
      
      expect(onSearchChange).toHaveBeenCalledWith("蛋撻");
    });

    it("有搜尋內容時應該顯示清除按鈕", () => {
      render(<SearchPanel {...defaultProps} searchQuery="測試" />);
      const clearButtons = screen.getAllByRole("button");
      const searchClearButton = clearButtons.find((btn) => 
        btn.querySelector('svg.lucide-x') && btn.closest('.relative')
      );
      expect(searchClearButton).toBeDefined();
    });
  });

  describe("搜尋所有選項", () => {
    it("應該渲染搜尋所有選項勾選框", () => {
      render(<SearchPanel {...defaultProps} />);
      expect(screen.getByText("搜尋所有選項")).toBeInTheDocument();
    });

    it("應該顯示勾選狀態", () => {
      render(<SearchPanel {...defaultProps} searchAllOptions={true} />);
      const checkbox = screen.getByLabelText("搜尋所有選項");
      expect(checkbox).toBeChecked();
    });

    it("點擊應該呼叫 onSearchAllOptionsChange", () => {
      const onSearchAllOptionsChange = vi.fn();
      render(<SearchPanel {...defaultProps} onSearchAllOptionsChange={onSearchAllOptionsChange} />);
      
      const checkbox = screen.getByLabelText("搜尋所有選項");
      fireEvent.click(checkbox);
      
      expect(onSearchAllOptionsChange).toHaveBeenCalledWith(true);
    });
  });

  describe("過濾重複優惠券", () => {
    it("應該渲染過濾重複優惠券勾選框且預設為勾選", () => {
      render(<SearchPanel {...defaultProps} />);
      const checkbox = screen.getByLabelText("過濾重複優惠券");
      expect(checkbox).toBeInTheDocument();
      expect(checkbox).toBeChecked();
    });

    it("當 hideDuplicates 為 false 時應顯示未勾選狀態", () => {
      render(<SearchPanel {...defaultProps} hideDuplicates={false} />);
      const checkbox = screen.getByLabelText("過濾重複優惠券");
      expect(checkbox).not.toBeChecked();
    });

    it("點擊應該呼叫 onHideDuplicatesChange", () => {
      const onHideDuplicatesChange = vi.fn();
      render(
        <SearchPanel
          {...defaultProps}
          hideDuplicates={true}
          onHideDuplicatesChange={onHideDuplicatesChange}
        />
      );

      const checkbox = screen.getByLabelText("過濾重複優惠券");
      fireEvent.click(checkbox);

      expect(onHideDuplicatesChange).toHaveBeenCalledWith(false);
    });
  });

  describe("餐點篩選器", () => {
    it("應該渲染所有餐點篩選按鈕", () => {
      render(<SearchPanel {...defaultProps} />);
      
      itemFilters.forEach((filter) => {
        expect(screen.getByText(filter.label)).toBeInTheDocument();
      });
    });

    it("點擊篩選按鈕應該呼叫 onFilterToggle", () => {
      const onFilterToggle = vi.fn();
      render(<SearchPanel {...defaultProps} onFilterToggle={onFilterToggle} />);
      
      fireEvent.click(screen.getByText("炸雞"));
      expect(onFilterToggle).toHaveBeenCalledWith("炸雞");
    });
  });

  describe("收藏篩選", () => {
    it("應該渲染收藏按鈕", () => {
      render(<SearchPanel {...defaultProps} />);
      expect(screen.getByText("收藏")).toBeInTheDocument();
    });

    it("點擊收藏按鈕應該呼叫 onToggleFavorites", () => {
      const onToggleFavorites = vi.fn();
      render(<SearchPanel {...defaultProps} onToggleFavorites={onToggleFavorites} />);
      
      fireEvent.click(screen.getByText("收藏"));
      expect(onToggleFavorites).toHaveBeenCalledTimes(1);
    });

    it("應該顯示收藏數量", () => {
      render(<SearchPanel {...defaultProps} favoritesCount={10} />);
      expect(screen.getByText("10")).toBeInTheDocument();
    });

    it("應該渲染收藏說明 popover 觸發按鈕", () => {
      const { container } = render(<SearchPanel {...defaultProps} />);
      const infoButton = container.querySelector('.lucide-info');
      expect(infoButton).toBeInTheDocument();
    });
  });

  describe("清除篩選", () => {
    it("當有篩選時應該顯示清除按鈕", () => {
      render(<SearchPanel {...defaultProps} activeFilters={{ "蛋撻": 1 }} />);
      expect(screen.getAllByText("清除").length).toBeGreaterThan(0);
    });

    it("當啟用收藏篩選時應該顯示清除按鈕", () => {
      render(<SearchPanel {...defaultProps} showFavoritesOnly={true} />);
      expect(screen.getAllByText("清除").length).toBeGreaterThan(0);
    });

    it("當沒有篩選時不應該顯示清除按鈕", () => {
      render(<SearchPanel {...defaultProps} />);
      expect(screen.queryByText("清除")).not.toBeInTheDocument();
    });

    it("點擊清除按鈕應該呼叫 onClearAll", () => {
      const onClearAll = vi.fn();
      render(<SearchPanel {...defaultProps} activeFilters={{ "蛋撻": 1 }} onClearAll={onClearAll} />);
      
      fireEvent.click(screen.getAllByText("清除")[0]);
      expect(onClearAll).toHaveBeenCalledTimes(1);
    });
  });

  describe("外送/自取篩選", () => {
    it("應該渲染外送與自取按鈕", () => {
      render(<SearchPanel {...defaultProps} />);
      expect(screen.getAllByRole("button", { name: /外送/ }).length).toBeGreaterThan(0);
      expect(screen.getAllByRole("button", { name: /自取/ }).length).toBeGreaterThan(0);
    });

    it("點擊外送應呼叫 onOrderTypeToggle('delivery')", () => {
      const onOrderTypeToggle = vi.fn();
      render(<SearchPanel {...defaultProps} onOrderTypeToggle={onOrderTypeToggle} />);
      fireEvent.click(screen.getAllByRole("button", { name: /外送/ })[0]);
      expect(onOrderTypeToggle).toHaveBeenCalledWith("delivery");
    });

    it("點擊自取應呼叫 onOrderTypeToggle('pickup')", () => {
      const onOrderTypeToggle = vi.fn();
      render(<SearchPanel {...defaultProps} onOrderTypeToggle={onOrderTypeToggle} />);
      fireEvent.click(screen.getAllByRole("button", { name: /自取/ })[0]);
      expect(onOrderTypeToggle).toHaveBeenCalledWith("pickup");
    });

    it("選中的選項 aria-pressed 應為 true", () => {
      render(<SearchPanel {...defaultProps} orderTypeFilter="pickup" />);
      screen.getAllByRole("button", { name: /自取/ }).forEach((button) => {
        expect(button).toHaveAttribute("aria-pressed", "true");
      });
      screen.getAllByRole("button", { name: /外送/ }).forEach((button) => {
        expect(button).toHaveAttribute("aria-pressed", "false");
      });
    });

    it("啟用外送/自取篩選時應該顯示清除按鈕", () => {
      render(<SearchPanel {...defaultProps} orderTypeFilter="delivery" />);
      expect(screen.getAllByText("清除").length).toBeGreaterThan(0);
    });
  });

  describe("結果計數", () => {
    it("應該顯示結果數量", () => {
      render(<SearchPanel {...defaultProps} resultCount={256} />);
      expect(screen.getByText("256")).toBeInTheDocument();
      expect(screen.getByText(/張優惠券/)).toBeInTheDocument();
    });

    it("應該正確顯示 0 個結果", () => {
      render(<SearchPanel {...defaultProps} resultCount={0} />);
      expect(screen.getByText("0")).toBeInTheDocument();
    });
  });

  describe("排序選擇", () => {
    it("應該渲染排序選擇器", () => {
      const { container } = render(<SearchPanel {...defaultProps} />);
      const sortTrigger = container.querySelector('[role="combobox"]');
      expect(sortTrigger).toBeInTheDocument();
    });

    it("應該同時渲染主要與次要排序下拉選單", () => {
      const { container } = render(<SearchPanel {...defaultProps} />);
      const sortTriggers = container.querySelectorAll('[role="combobox"]');
      expect(sortTriggers).toHaveLength(2);
    });
  });

  describe("價格區間篩選", () => {
    it("應該渲染價格快捷按鈕", () => {
      render(<SearchPanel {...defaultProps} />);
      expect(screen.getAllByText("$100以下").length).toBeGreaterThan(0);
      expect(screen.getAllByText("$100-200").length).toBeGreaterThan(0);
      expect(screen.getAllByText("$200以上").length).toBeGreaterThan(0);
    });

    it("點擊快捷按鈕應呼叫 onPriceRangeChange", () => {
      const onPriceRangeChange = vi.fn();
      render(<SearchPanel {...defaultProps} onPriceRangeChange={onPriceRangeChange} />);
      
      fireEvent.click(screen.getAllByText("$100以下")[0]);
      expect(onPriceRangeChange).toHaveBeenCalledWith([0, 100]);
    });

    it("價格篩選啟用時應顯示清除按鈕", () => {
      render(<SearchPanel {...defaultProps} priceRange={[0, 100]} />);
      expect(screen.getAllByText("清除").length).toBeGreaterThan(0);
    });

    it("應該渲染自訂按鈕", () => {
      render(<SearchPanel {...defaultProps} />);
      expect(screen.getAllByText("自訂").length).toBeGreaterThan(0);
    });
  });
  describe("自訂價格輸入框", () => {
    beforeAll(() => {
      // Radix Slider / Popper rely on ResizeObserver, which jsdom lacks
      globalThis.ResizeObserver = class {
        observe() {}
        unobserve() {}
        disconnect() {}
      };
    });

    const openCustomPopover = () => {
      fireEvent.click(screen.getAllByText("自訂")[0]);
    };

    it("開啟時輸入框應顯示目前範圍", () => {
      render(<SearchPanel {...defaultProps} priceRange={[100, 300]} />);
      openCustomPopover();

      expect((screen.getByLabelText("最低價格") as HTMLInputElement).value).toBe("100");
      expect((screen.getByLabelText("最高價格") as HTMLInputElement).value).toBe("300");
    });

    it("上限超過最大值 blur 後應套用最大值", () => {
      const onPriceRangeChange = vi.fn();
      render(
        <SearchPanel {...defaultProps} priceRange={[100, 300]} onPriceRangeChange={onPriceRangeChange} />
      );
      openCustomPopover();

      const maxInput = screen.getByLabelText("最高價格") as HTMLInputElement;
      fireEvent.change(maxInput, { target: { value: "999" } });
      fireEvent.focusOut(maxInput);

      expect(onPriceRangeChange).toHaveBeenCalledWith([100, 500]);
      expect(maxInput.value).toBe("500");
    });

    it("下限大於上限 blur 後應改為等於上限", () => {
      const onPriceRangeChange = vi.fn();
      render(
        <SearchPanel {...defaultProps} priceRange={[100, 300]} onPriceRangeChange={onPriceRangeChange} />
      );
      openCustomPopover();

      const minInput = screen.getByLabelText("最低價格") as HTMLInputElement;
      fireEvent.change(minInput, { target: { value: "400" } });
      fireEvent.focusOut(minInput);

      expect(onPriceRangeChange).toHaveBeenCalledWith([300, 300]);
      expect(minInput.value).toBe("300");
    });

    it("輸入空白 blur 後應恢復原值且不觸發篩選", () => {
      const onPriceRangeChange = vi.fn();
      render(
        <SearchPanel {...defaultProps} priceRange={[100, 300]} onPriceRangeChange={onPriceRangeChange} />
      );
      openCustomPopover();

      const minInput = screen.getByLabelText("最低價格") as HTMLInputElement;
      fireEvent.change(minInput, { target: { value: "" } });
      fireEvent.focusOut(minInput);

      expect(onPriceRangeChange).not.toHaveBeenCalled();
      expect(minInput.value).toBe("100");
    });

    it("輸入框文字與原本的值相同時 blur 應直接略過不觸發篩選", () => {
      const onPriceRangeChange = vi.fn();
      render(
        <SearchPanel {...defaultProps} priceRange={[100, 300]} onPriceRangeChange={onPriceRangeChange} />
      );
      openCustomPopover();

      const minInput = screen.getByLabelText("最低價格") as HTMLInputElement;
      fireEvent.focusOut(minInput);

      expect(onPriceRangeChange).not.toHaveBeenCalled();
    });
  });
});
