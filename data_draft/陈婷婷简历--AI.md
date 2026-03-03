---
source: 陈婷婷简历--AI.pdf
source_path: data/陈婷婷简历--AI.pdf
file_path: data/陈婷婷简历--AI.pdf
file_name: 陈婷婷简历--AI.pdf
file_type: application/pdf
file_size: 178092
creation_date: 2025-12-29
last_modified_date: 2025-12-29
---


# 陈婷婷

联系电话：18200296619

邮箱：18200296619@163.com

学历：硕士

# 自我评价

学习能力强,好奇爱探索,团结互助

# 专业技能

- 熟悉AI大模型应用开发,熟练掌握智能体设计搭建;获得《阿里云大模型高级工程师 ACP认证》
- 熟悉以kubernetes为核心的云原生分布式架构体系,熟练掌握声明式api以及控制器开发;获得CNCF颁发的《CKA认证》
- 熟悉分布式系统架构与设计,围绕扩展性、高可用、可维护性,实施缓存、异步、消息队列、共识、分布式锁等技术
- 熟悉主流数据库和中间件,包括Mysql、MongoDB、Redis、Kafka、Etcd、Elasticsearch、Nginx、Prometheus
- 熟悉Linux操作系统基本命令,计算机网络协议
- 熟悉golang、python、java语言特性.获得Apsara Clouder基础技能认证《阿里巴巴编码规范(Java)》;具备5年golang开发经验,2年java开发经验,1年python开发经验

# 教育背景

- 2015.9~2018.6
- 四川大学 硕士学位 模式识别与智能控制
- 2011.9~2015.6
- 四川大学 学士学位 电信信息工程(第一专业) 人力资源管理(第二专业)

# 工作经历

- 2022.3~2024.9
- 字节跳动科技有限公司 云原生-多云混合云 高级开发工程师
- 2018.11~2022.3
- 平安科技 中间件服务组 高级开发工程师
- 2018.7~2018.9
- 上海斐讯云计算有限公司 开发工程师

# AI实践

# 斯坦福AI小镇实践&#x26;优化

项目描述：AI小镇是斯坦福大学的一个multi-agent研究项目(https://github.com/joonspk-research/generative_agents),基于一个游戏小世界实现角色Agent的自我规划和角色间的交互,基于记忆流和反思机制实现角色的自更新.实践项目地址:https://github.com/ctt666/generative_agents_qwen

# 实践内容:

1. 提升容错,可运维性.通过调整大模型参数、prompt优化和容错处理,实现可靠的multi-agent交互
2. 减少token资源消耗,提升agent规划响应性能.在灵活交互同时,减少流程响应时间,提升llm利用率.
3. 记忆流升级.保留项目中记忆反思的特性,新增记忆流节点与向量的持久化接口,分别持久化到数据库Mysql、Milvus.




# AI实践

# OpenManus规划助⼿

项⽬描 述 ：OpenManus 是 参 照Manus 构 建 的 开 源 项⽬(https://github.com/FoundationAgents/OpenManus) . 作 为M a n u s 的 实 际 体 验 者,针 对 OpenManus⽬前的不⾜,针对性进⾏问题优化和UI构建,实现了⼀款Manus 克隆版本的浏览器应⽤(https://github.com/ctt666/openmanus-all-in-one).

# 实践内容:

1. 结合Cursor实现Vibe coding: 类Manus⻚⾯设计和前后端⻚⾯请求响应
2. 针对复杂任务,优化PlanFlow的多步骤上下⽂处理和human交互流程.提升过程处理的流畅度和输出结果的准确度.
3. 丰富Agent能⼒:接⼊浏览器搜索、天⽓查询、地点查询、⽂件操作等MCP server.

# 项⽬经历

# 项⽬名称：云原⽣敏捷交付平台（CADP,Cloud Native Agility Deliver Platform）

项⽬描述：CADP作为⽕⼭引擎私有化交付的平台⼯具,帮助⽕⼭引擎上的各个云产品以 云上/云下 兼容的⽅式(同⼀套配置规范)⼀键部署到私有化场景中(全栈板/敏捷板).平台架构主要分为构建和运⾏时模块,其中构建模块主要负责产品接⼊的⼀体化cicd,包括⽩屏化的产品特性开发、测试、以及包的构建发布;运⾏时模块,则为私有化产品提供⼀个以kuberneets和离线源为中⼼的运⾏时底座,为产品提供统⼀的⽣命周期管理和中间件基础设置⽀持.

技术栈：kubernetes、golang、helm、kubebuilder

# 核⼼技术：

1. 基于声明式API思想,制定统⼀配置规范(基于GoTemplate实现)
2. 基于kubernetes开发CRD和控制器,实现对Paas产品的统⼀⽣命周期管理以及中间件provider
3. 融合内部公有云cicd平台,完成产品从特性需求到版本发布的整体交付流程

# 项⽬经历

# 项⽬名称：全栈版Paas平台

项⽬描述：全栈版是⽕⼭引擎私有化交付的重要产品,涵盖基础设施(Iaas)、数据库平 台、Saas平台和Paas平台.其中,Paas平台中的产品除了依赖CADP作为基础底座和构建平台外,更多的注重私有化场景中的容灾⽀持和交付效率.

技术栈：kubernetes、python、⼯作流

# 核⼼技术：

1. 基于全栈板⼯作流规范,实现Paas平台配置⾃动注⼊和部署流程编排
2. 基于kubernetes topology实现Paas平台异地容灾的同城双活
3. 基于kubernetes双集群,实现两地三中⼼的异地容灾架构,解决了城市级容灾问题

