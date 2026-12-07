import type { ThemeConfig } from 'antd';

export const showroomTheme: ThemeConfig = {
  token: {
    colorPrimary: '#476C78',
    colorInfo: '#476C78',
    colorSuccess: '#3F7D68',
    colorWarning: '#B47A3C',
    colorError: '#B94A48',
    colorText: '#1F292D',
    colorTextSecondary: '#657277',
    colorBgBase: '#F6F7F7',
    colorBgContainer: '#FFFFFF',
    colorBorder: '#E1E6E7',
    colorBorderSecondary: '#EDF0F1',
    borderRadius: 14,
    borderRadiusLG: 20,
    controlHeight: 40,
    fontSize: 14,
    fontFamily: "'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif",
    boxShadowSecondary: '0 18px 48px rgba(29, 47, 54, 0.10)',
  },
  components: {
    Button: {
      borderRadius: 12,
      controlHeight: 40,
      fontWeight: 600,
      primaryShadow: '0 8px 20px rgba(71, 108, 120, 0.20)',
    },
    Card: {
      borderRadiusLG: 18,
      colorBorderSecondary: '#E7EBEC',
    },
    Segmented: {
      itemSelectedBg: '#FFFFFF',
      itemSelectedColor: '#1F292D',
      trackBg: '#EDF0F1',
    },
    Select: {
      controlHeight: 42,
      borderRadius: 12,
    },
    Slider: {
      railBg: '#DFE5E6',
      railHoverBg: '#D5DDDF',
      trackBg: '#6E929D',
      trackHoverBg: '#476C78',
      handleColor: '#476C78',
    },
    Tabs: {
      itemColor: '#758186',
      itemSelectedColor: '#314F59',
      inkBarColor: '#476C78',
      titleFontSize: 14,
    },
    Tag: {
      borderRadiusSM: 999,
      fontSizeSM: 12,
    },
  },
};
