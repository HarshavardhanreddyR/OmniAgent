# OmniAgent Evidence Dify Tool

Python 3.12，依赖dify-plugin。管理员在provider的policy_json中配置来源、字段与完整expected；工具调用只有records_json。无API Key、模型、外部网络或消息发送。

先从仓库根目录执行`python -B -m connectors.dify.build /absolute/new/build-dir`，把SDK复制至vendor，再使用官方Dify插件CLI对生成目录打包。生成目录的main.py会优先使用vendor。本轮本地测试了Tool.invoke及PluginRegistration的manifest/provider/tool/assets加载，未连接Dify daemon或发布Marketplace。

工具返回完整JSON。工作流必须只在allowed为true时交付output；失败结果中的audit用于修正或人审，不能把非空suggestion自动视作通过。
